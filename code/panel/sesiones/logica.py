"""Reglas para grabar, consultar y comparar sesiones."""

import time
from collections.abc import Callable, Mapping, Sequence
from typing import NamedTuple
from uuid import uuid4

from contratos.csi import LoteInvalido, decodificar
from contratos.mensajes import (
    CorregirSesion,
    CrearCarpeta,
    DetenerSesion,
    EliminarCarpeta,
    EliminarSesion,
    Etiqueta,
    IniciarSesion,
    Modo,
    OrganizarSesiones,
    RenombrarCarpeta,
    SensorSesion,
)
from panel.comun.casa import SensorDeCasa
from panel.comun.csi import describir_paquete
from panel.sesiones.datos import Archivo
from panel.sesiones.ordenes import Grabadora

MAXIMO = 5000  # Filas de cada tipo por petición: unos 20 minutos de un sensor.
CAMPOS_SENSOR = ("habitacion", "antena", "modo", "distancia_m")


def _ahora() -> int:
    return time.time_ns() // 1_000_000


class SesionDesconocida(Exception):
    pass


class DatoNoValido(ValueError):
    pass


class SensorElegido(NamedTuple):
    id: str
    modo: Modo
    distancia_m: float | None


class Sesiones:
    def __init__(
        self,
        archivo: Archivo,
        grabadora: Grabadora,
        sensores: Callable[[], Mapping[str, SensorDeCasa]],
        hora: Callable[[], int] = _ahora,
    ):
        self._hora = hora
        self._archivo = archivo
        self._grabadora = grabadora
        self._sensores = sensores

    # --- Consultar ---

    def lista(
        self, etiquetas: Sequence[int], carpeta: int | None = None, sin_carpeta: bool = False
    ) -> dict:
        sesiones = self._archivo.sesiones(etiquetas, carpeta, sin_carpeta)
        return {"sesiones": sesiones, "grabacion": self._grabacion()}

    def grabacion(self) -> dict:
        """Si se puede grabar y qué se está grabando, sin leer toda la lista."""
        datos = self._grabacion()
        en_curso = datos["estado"] and datos["estado"]["sesion_id"]
        nombre = self._archivo.nombre(en_curso) if en_curso is not None else None
        return datos | {"nombre": nombre, "hora": self._hora()}

    def _grabacion(self) -> dict:
        estado = self._grabadora.estado
        return {
            "disponible": self._grabadora.disponible,
            "estado": estado.model_dump(mode="json") if estado is not None else None,
        }

    def etiquetas(self) -> list[dict]:
        return self._archivo.etiquetas()

    def ver(self, sesion_id: int) -> dict:
        sesion = self._archivo.sesion(sesion_id)
        if sesion is None:
            raise SesionDesconocida
        return sesion

    def linea(self, sesion_id: int, sensor_id: str, desde: int, hasta: int) -> dict:
        """Lecturas y resultados en orden, sin los valores por subportadora, que ocupan mucho."""
        self._comprobar_sensor(sesion_id, sensor_id)
        lecturas = self._archivo.lecturas(sesion_id, sensor_id, desde, hasta, MAXIMO + 1)
        resultados = self._archivo.resultados(sesion_id, sensor_id, desde, hasta, MAXIMO + 1)
        # Si no cabe todo, se corta en el mismo momento para ambos y se dice por dónde seguir.
        cortes = [filas[MAXIMO]["instante"] for filas in (lecturas, resultados) if filas[MAXIMO:]]
        siguiente = min(cortes) if cortes else None
        if siguiente is not None:
            lecturas = [fila for fila in lecturas if fila["instante"] < siguiente]
            resultados = [fila for fila in resultados if fila["instante"] < siguiente]
        for resultado in resultados:
            resultado["pasos"] = [
                paso for paso in resultado["pasos"] if not isinstance(paso["valor"], list)
            ]
        return {"lecturas": lecturas, "resultados": resultados, "siguiente": siguiente}

    def instante(self, sesion_id: int, sensor_id: str, instante: int) -> dict:
        self._comprobar_sensor(sesion_id, sensor_id)
        datos = self._archivo.en_instante(sesion_id, sensor_id, instante)
        lote = datos.pop("lote")
        csi, error = None, None
        if lote is not None:
            try:
                paquetes = decodificar(lote["datos"]).paquetes
            except LoteInvalido as fallo:
                # Una parte ilegible no impide ver el resto (CU-09, A4).
                error = str(fallo)
            else:
                csi = {
                    "secuencia": lote["secuencia"],
                    "instante": lote["instante"],
                    "paquetes": len(paquetes),
                } | describir_paquete(paquetes[-1])
        return datos | {"csi": csi, "csi_ilegible": error}

    def _comprobar_sensor(self, sesion_id: int, sensor_id: str) -> None:
        if sensor_id not in [sensor["id"] for sensor in self.ver(sesion_id)["sensores"]]:
            raise DatoNoValido("Ese sensor no participó en la sesión")

    def comparar(self, primera: int, segunda: int) -> dict:
        a, b = self.ver(primera), self.ver(segunda)
        return {"a": a, "b": b} | diferencias(a, b)

    # --- Grabar ---

    def iniciar(
        self,
        nombre: str,
        notas: str | None,
        etiquetas: Sequence[Etiqueta],
        elegidos: Sequence[SensorElegido],
        carpetas: Sequence[int] = (),
    ) -> int | None:
        registrados = self._sensores()
        sensores = []
        for elegido in elegidos:
            if (sensor := registrados.get(elegido.id)) is None:
                raise DatoNoValido(f"El sensor «{elegido.id}» no está registrado o activo")
            # La antena y la habitación se toman de la configuración, no de quien lo pide.
            sensores.append(
                SensorSesion(
                    sensor_id=elegido.id,
                    habitacion=sensor.habitacion,
                    antena=sensor.antena,
                    modo=elegido.modo,
                    distancia_m=elegido.distancia_m,
                )
            )
        return self._grabadora.ordenar(
            IniciarSesion(
                orden_id=uuid4(),
                nombre=nombre,
                notas=notas,
                etiquetas=tuple(etiquetas),
                sensores=tuple(sensores),
                carpetas=tuple(carpetas),
            )
        ).sesion_id

    def detener(self, sesion_id: int) -> None:
        self._grabadora.ordenar(DetenerSesion(orden_id=uuid4(), sesion_id=sesion_id))

    def corregir(
        self, sesion_id: int, nombre: str, notas: str | None, etiquetas: Sequence[Etiqueta]
    ) -> None:
        self.ver(sesion_id)
        self._grabadora.ordenar(
            CorregirSesion(
                orden_id=uuid4(),
                sesion_id=sesion_id,
                nombre=nombre,
                notas=notas,
                etiquetas=tuple(etiquetas),
            )
        )

    def eliminar(self, sesion_id: int) -> None:
        self.ver(sesion_id)
        self._grabadora.ordenar(EliminarSesion(orden_id=uuid4(), sesion_id=sesion_id))

    # --- Carpetas ---

    def carpetas(self) -> dict:
        return self._archivo.carpetas()

    def crear_carpeta(self, nombre: str) -> int | None:
        return self._grabadora.ordenar(CrearCarpeta(orden_id=uuid4(), nombre=nombre)).carpeta_id

    def renombrar_carpeta(self, carpeta_id: int, nombre: str) -> None:
        self._grabadora.ordenar(
            RenombrarCarpeta(orden_id=uuid4(), carpeta_id=carpeta_id, nombre=nombre)
        )

    def eliminar_carpeta(self, carpeta_id: int) -> None:
        self._grabadora.ordenar(EliminarCarpeta(orden_id=uuid4(), carpeta_id=carpeta_id))

    def organizar(
        self, sesiones: Sequence[int], anadir: Sequence[int], quitar: Sequence[int]
    ) -> None:
        self._grabadora.ordenar(
            OrganizarSesiones(
                orden_id=uuid4(),
                sesiones=tuple(sesiones),
                anadir=tuple(anadir),
                quitar=tuple(quitar),
            )
        )


def diferencias(a: dict, b: dict) -> dict:
    """En qué se distinguen las etiquetas y la configuración de dos sesiones."""
    nombres_a, nombres_b = ([e["nombre"] for e in s["etiquetas"]] for s in (a, b))
    sensores_a, sensores_b = ({s["id"]: s for s in x["sensores"]} for x in (a, b))
    cambios = [
        {"sensor": sensor, "campo": campo, "a": sensores_a[sensor][campo],
         "b": sensores_b[sensor][campo]}
        for sensor in sorted(sensores_a.keys() & sensores_b.keys())
        for campo in CAMPOS_SENSOR
        if sensores_a[sensor][campo] != sensores_b[sensor][campo]
    ]  # fmt: skip

    def configuraciones(sesion: dict) -> dict[str, list]:
        por_nombre: dict[str, list] = {}
        for algoritmo in sesion["algoritmos"]:
            por_nombre.setdefault(algoritmo["nombre"], []).append(
                {"version": algoritmo["version"], "parametros": algoritmo["parametros"]}
            )
        return por_nombre

    algoritmos_a, algoritmos_b = configuraciones(a), configuraciones(b)
    distintos = [
        {"algoritmo": nombre, "a": algoritmos_a.get(nombre, []), "b": algoritmos_b.get(nombre, [])}
        for nombre in sorted(algoritmos_a.keys() | algoritmos_b.keys())
        if algoritmos_a.get(nombre) != algoritmos_b.get(nombre)
    ]
    return {
        "etiquetas": {
            "solo_a": [nombre for nombre in nombres_a if nombre not in nombres_b],
            "solo_b": [nombre for nombre in nombres_b if nombre not in nombres_a],
        },
        "sensores": {
            "solo_a": sorted(sensores_a.keys() - sensores_b.keys()),
            "solo_b": sorted(sensores_b.keys() - sensores_a.keys()),
            "cambios": cambios,
        },
        "algoritmos": distintos,
        # Con versiones distintas, las puntuaciones pueden usar escalas diferentes.
        "escalas_distintas": any(
            {c["version"] for c in d["a"]} != {c["version"] for c in d["b"]}
            for d in distintos
            if d["a"] and d["b"]  # Si falta en una, no hay puntuaciones que confundir.
        ),
    }
