"""Reglas de grabación. Sin MQTT, SQLite ni reloj."""

import json
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import NamedTuple

from captura.entrada import Config, Csi, Lectura, Traza
from contratos.mensajes import (
    ConfigAlgoritmo,
    EstadoCaptura,
    Etiqueta,
    IniciarSesion,
    Recuento,
    TipoEtiqueta,
)

LIBRE_MINIMO = 0.10  # Parte del disco (CU-08, A7)


class OrdenRechazada(Exception):
    """El mensaje se muestra tal cual a quien dio la orden."""


# --- Datos descriptivos ---


def limpiar(texto: str, que: str) -> str:
    texto = " ".join(unicodedata.normalize("NFC", texto).split())
    if not texto or not texto.isprintable():
        raise OrdenRechazada(f"{que} no puede estar en blanco ni tener caracteres invisibles")
    return texto


def revisar_etiquetas(etiquetas: Iterable[Etiqueta]) -> list[Etiqueta]:
    """Sin repeticiones y con al menos una de situación (base_datos.md, sección 6)."""
    distintas: dict[str, Etiqueta] = {}
    for etiqueta in etiquetas:
        nombre = limpiar(etiqueta.nombre, "Una etiqueta")
        anterior = distintas.setdefault(
            nombre.casefold(), Etiqueta(nombre=nombre, tipo=etiqueta.tipo)
        )
        if anterior.tipo != etiqueta.tipo:
            raise OrdenRechazada(f"La etiqueta «{nombre}» aparece con dos tipos distintos")
    if not any(e.tipo is TipoEtiqueta.SITUACION for e in distintas.values()):
        raise OrdenRechazada("Falta una etiqueta de situación")
    return list(distintas.values())


def revisar_inicio(orden: IniciarSesion, conectados: set[str]) -> None:
    sensores = [sensor.sensor_id for sensor in orden.sensores]
    if len(set(sensores)) != len(sensores):
        raise OrdenRechazada("Hay un sensor repetido")
    if not conectados.intersection(sensores):
        raise OrdenRechazada("Ninguno de los sensores elegidos está conectado")


def comprobar_espacio(libre: float) -> None:
    if libre < LIBRE_MINIMO:
        raise OrdenRechazada(f"Queda menos del {LIBRE_MINIMO:.0%} del disco libre")


# --- Datos grabados ---


@dataclass
class Numerador:
    """Numera lo que se guarda: un hueco en la secuencia es un dato perdido (RNF-18)."""

    _origen: int | None = None
    _guardada: int = -1
    recibidos: int = 0
    perdidos: int = 0

    def siguiente(self, origen: int) -> int:
        salto = 1
        # Si la numeración de origen retrocede, es que quien la pone se ha reiniciado.
        if self._origen is not None and origen > self._origen:
            salto = origen - self._origen
        self._origen = origen
        self._guardada += salto
        self.recibidos += 1
        self.perdidos += salto - 1
        return self._guardada


class Algoritmo(NamedTuple):
    nombre: str
    version: str
    parametros: str  # JSON


class FilaLectura(NamedTuple):
    sensor_id: str
    secuencia: int
    instante: int
    puntuacion: float | None
    umbral: float | None
    movimiento: bool | None


class FilaCsi(NamedTuple):
    sensor_id: str
    secuencia: int
    recibido_en: int
    num_paquetes: int
    formato: int
    datos: bytes


class FilaResultado(NamedTuple):
    algoritmo: Algoritmo
    sensor_id: str
    instante: int
    conclusion: str
    pasos: str  # JSON


@dataclass
class Pendiente:
    """Lo recibido y aún sin guardar."""

    algoritmos: list[Algoritmo] = field(default_factory=list)
    lecturas: list[FilaLectura] = field(default_factory=list)
    csi: list[FilaCsi] = field(default_factory=list)
    resultados: list[FilaResultado] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.algoritmos or self.lecturas or self.csi or self.resultados)


def _json(valor: object) -> str:
    return json.dumps(valor, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _algoritmo(nombre: str, version: str, config: ConfigAlgoritmo | None) -> Algoritmo:
    # Si no se conoce la configuración de esa versión, consta sin parámetros.
    parametros = config.parametros if config is not None and config.version == version else {}
    return Algoritmo(nombre, version, _json(parametros))


Configs = dict[tuple[str, str], ConfigAlgoritmo]  # Por algoritmo y sensor


class Grabacion:
    """La sesión en curso. Solo recoge datos de sus sensores."""

    def __init__(
        self, sesion_id: int, nombre: str, inicio: int, sensores: Iterable[str], configs: Configs
    ):
        self.sesion_id = sesion_id
        self.nombre = nombre
        self.inicio = inicio
        self._sensores = frozenset(sensores)
        self._configs = {clave: c for clave, c in configs.items() if clave[1] in self._sensores}
        self._lecturas: dict[str, Numerador] = defaultdict(Numerador)
        self._csi: dict[str, Numerador] = defaultdict(Numerador)
        self._resultados = 0
        self.pendiente = Pendiente(
            [_algoritmo(nombre, c.version, c) for (nombre, _), c in self._configs.items()]
        )

    def recibir(self, entrada: Csi | Lectura | Config | Traza, instante: int) -> None:
        if entrada.sensor_id not in self._sensores:
            return
        match entrada:
            case Csi(sensor_id=sensor):
                secuencia = self._csi[sensor].siguiente(entrada.secuencia)
                self.pendiente.csi.append(
                    FilaCsi(sensor, secuencia, instante, entrada.num_paquetes, entrada.formato,
                            entrada.datos)
                )  # fmt: skip
            case Lectura(sensor_id=sensor, lectura=lectura):
                secuencia = self._lecturas[sensor].siguiente(lectura.secuencia)
                self.pendiente.lecturas.append(
                    FilaLectura(sensor, secuencia, lectura.instante, lectura.puntuacion,
                                lectura.umbral, lectura.movimiento)
                )  # fmt: skip
            case Config(algoritmo=nombre, sensor_id=sensor, config=None):
                self._configs.pop((nombre, sensor), None)
            case Config(algoritmo=nombre, sensor_id=sensor, config=config):
                self._configs[nombre, sensor] = config
                self.pendiente.algoritmos.append(_algoritmo(nombre, config.version, config))
            case Traza(algoritmo=nombre, sensor_id=sensor, traza=traza):
                self._resultados += 1
                config = self._configs.get((nombre, sensor))
                pasos = traza.model_dump(mode="json", include={"pasos"})["pasos"]
                self.pendiente.resultados.append(
                    FilaResultado(_algoritmo(nombre, traza.version, config), sensor,
                                  traza.instante, traza.conclusion, _json(pasos))
                )  # fmt: skip

    def estado(self) -> EstadoCaptura:
        return EstadoCaptura(
            sesion_id=self.sesion_id,
            inicio=self.inicio,
            lecturas=_recuento(self._lecturas.values()),
            csi=_recuento(self._csi.values()),
            resultados=self._resultados,
        )


def _recuento(numeradores: Iterable[Numerador]) -> Recuento:
    numeradores = list(numeradores)
    return Recuento(
        recibidos=sum(n.recibidos for n in numeradores),
        perdidos=sum(n.perdidos for n in numeradores),
    )
