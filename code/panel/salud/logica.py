"""Decide qué se puede afirmar de cada parte del sistema (CU-07)."""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from contratos.mensajes import SALUD_CADUCA_MS, EstadoModulo, SaludModulo
from panel import VERSION
from panel.comun.casa import CasaIlegible, SensorDeCasa
from panel.comun.eventos import Valor, valor_actual
from panel.salud.datos import EventosIlegibles, Visto

# Al arrancar el panel o volver el broker, los demás tardan un poco en dar señal.
ESPERA_MS = 15_000

# Qué deja de funcionar sin cada módulo. Los de versiones futuras se añaden con ellas.
AFECTA = {
    "ingesta": "No se registran movimientos: el estado y el histórico no se actualizan",
    "captura": "No se pueden grabar sesiones ni llega la señal de la placa de laboratorio",
    "analisis": "Los algoritmos propios no calculan nada",
}
SIMULADOR = "simulador"  # No forma parte del sistema: solo se muestra mientras funciona.


class Estado(StrEnum):
    FUNCIONA = "funciona"
    CAIDO = "caido"
    DESCONOCIDO = "desconocido"


@dataclass(frozen=True)
class Modulo:
    nombre: str
    estado: Estado
    ultima_senal: int | None
    version: str | None
    afecta: str | None  # Solo si está caído


@dataclass(frozen=True)
class Sensor:
    id: str
    nombre: str
    habitacion: str | None
    estado: Estado
    ultima_senal: int | None
    detalle: str | None = None


@dataclass(frozen=True)
class Informe:
    hora: int
    broker: Estado
    broker_ultima_senal: int | None
    modulos: list[Modulo]
    sensores: list[Sensor] | None  # None: no se pueden leer las bases


class _Conexion(Protocol):
    @property
    def conectada_desde(self) -> int | None: ...


@dataclass
class _Oido:
    ultimo: SaludModulo
    funcionaba_en: int | None = None


def _ahora() -> int:
    return time.time_ns() // 1_000_000


class Salud:
    conexion: _Conexion

    def __init__(
        self,
        casa: Callable[[], dict[str, SensorDeCasa]],
        vistos: Callable[[], dict[str, Visto]],
        hora: Callable[[], int] = _ahora,
    ):
        self._casa, self._vistos, self._hora = casa, vistos, hora
        self._cerrojo = threading.Lock()
        self._oidos: dict[str, _Oido] = {}
        self._ultimo_mensaje: int | None = None

    def recibir(self, tema: str, valor: bytes, _retenido: bool) -> None:
        nombre = tema.rsplit("/", 1)[-1]
        if not valor:  # Se ha parado a propósito, como el simulador.
            with self._cerrojo:
                self._oidos.pop(nombre, None)
            return
        salud, ahora = SaludModulo.model_validate_json(valor), self._hora()
        with self._cerrojo:
            self._ultimo_mensaje = ahora
            oido = self._oidos.setdefault(nombre, _Oido(salud))
            oido.ultimo = salud
            # El instante de `caido` no es el de la caída: no cuenta como señal.
            if salud.estado is EstadoModulo.FUNCIONA:
                oido.funcionaba_en = min(salud.instante, ahora)

    def informe(self) -> Informe:
        ahora, desde = self._hora(), self.conexion.conectada_desde
        with self._cerrojo:
            modulos = {n: self._modulo(n, ahora, desde) for n in (*AFECTA, SIMULADOR)}
            ultima = self._ultimo_mensaje if desde is None else ahora
        modulos["panel"] = Modulo("panel", Estado.FUNCIONA, ahora, VERSION, None)  # Responde él.
        if modulos[SIMULADOR].estado is not Estado.FUNCIONA:
            del modulos[SIMULADOR]
        return Informe(
            ahora,
            Estado.CAIDO if desde is None else Estado.FUNCIONA,
            ultima,
            list(modulos.values()),
            self._sensores(ahora, modulos["ingesta"].estado is Estado.FUNCIONA),
        )

    def _modulo(self, nombre: str, ahora: int, conectada_desde: int | None) -> Modulo:
        oido = self._oidos.get(nombre)
        senal = oido.funcionaba_en if oido else None
        if conectada_desde is None:
            estado = Estado.DESCONOCIDO
        elif oido and oido.ultimo.estado is EstadoModulo.CAIDO:
            estado = Estado.CAIDO
        elif senal is not None and ahora - senal < SALUD_CADUCA_MS:
            estado = Estado.FUNCIONA
        else:
            esperando = ahora - conectada_desde < ESPERA_MS
            estado = Estado.DESCONOCIDO if esperando else Estado.CAIDO
        afecta = AFECTA.get(nombre) if estado is Estado.CAIDO else None
        return Modulo(nombre, estado, senal, oido.ultimo.version if oido else None, afecta)

    def _sensores(self, ahora: int, hay_ingesta: bool) -> list[Sensor] | None:
        try:
            casa, vistos = self._casa(), self._vistos()
        except (CasaIlegible, EventosIlegibles):
            return None
        return [
            Sensor(
                sensor_id,
                sensor.nombre,
                sensor.habitacion,
                *_estado_sensor(sensor, vistos.get(sensor_id), ahora, hay_ingesta),
            )
            for sensor_id, sensor in sorted(casa.items(), key=lambda s: (s[1].nombre, s[0]))
        ]


def _estado_sensor(
    sensor: SensorDeCasa, visto: Visto | None, ahora: int, hay_ingesta: bool
) -> tuple[Estado, int | None, str | None]:
    if visto is None:
        estado = Estado.CAIDO if hay_ingesta else Estado.DESCONOCIDO
        return estado, None, "Nunca ha dado señal"
    ultima = visto.actualizado_en if visto.conectado else visto.desconectado_en
    if not hay_ingesta:
        return Estado.DESCONOCIDO, ultima, None  # Lo guardado puede haber cambiado.
    if not visto.conectado:
        return Estado.CAIDO, ultima, None
    if sensor.uso == "laboratorio":
        return Estado.FUNCIONA, ahora, None  # No envía lecturas: basta con que siga conectado.
    if visto.movimiento is None and not visto.calibrando:
        return Estado.CAIDO, visto.desconectado_en, "Está conectado, pero no envía lecturas"
    valor = valor_actual(*visto[:4], ahora)
    if valor is Valor.SIN_DATOS:
        return Estado.DESCONOCIDO, ultima, None
    return Estado.FUNCIONA, ultima, "Calibrando" if valor is Valor.CALIBRANDO else None
