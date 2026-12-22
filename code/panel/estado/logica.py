"""Convierte lo que se sabe de cada sensor en el estado de cada habitación (CU-03)."""

import time
from collections.abc import Callable
from dataclasses import dataclass

from panel.comun.eventos import Valor, valor_actual
from panel.estado.datos import Habitacion, SensorAsignado, Situacion


@dataclass(frozen=True)
class EstadoSensor:
    valor: Valor
    desde: int | None  # None: no se sabe
    estimado: bool = False  # Empezó antes, sin que el sistema lo viera


@dataclass(frozen=True)
class EstadoHabitacion:
    id: int
    nombre: str
    estado: Valor
    desde: int | None
    estimado: bool


def _ahora() -> int:
    return time.time_ns() // 1_000_000


def _ultimo(*instantes: int | None) -> int | None:
    return max((i for i in instantes if i is not None), default=None)


def estado_sensor(sensor: SensorAsignado, situacion: Situacion | None, ahora: int) -> EstadoSensor:
    if situacion is None:
        return EstadoSensor(Valor.SIN_DATOS, None)
    valor, desde = _interpretar(situacion, ahora)
    estimado = valor is Valor.MOVIMIENTO and situacion.evento_estimado
    if desde is not None and desde < sensor.desde:
        # Lo anterior a la asignación ocurrió en otra habitación.
        desde, estimado = sensor.desde, False
    return EstadoSensor(valor, desde, estimado)


def _interpretar(s: Situacion, ahora: int) -> tuple[Valor, int | None]:
    valor = valor_actual(s.conectado, s.calibrando, s.movimiento, s.actualizado_en, ahora)
    match valor:
        case Valor.MOVIMIENTO:
            desde = s.evento_inicio
        case Valor.SIN_MOVIMIENTO:
            desde = _ultimo(s.ultimo_fin, s.ultima_incidencia)
        case Valor.SIN_DATOS if s.conectado:
            desde = s.actualizado_en  # Dejó de contar cosas sin desconectarse.
        case _:
            desde = s.ultima_incidencia
    return valor, desde


def estado_habitacion(habitacion: Habitacion, sensores: list[EstadoSensor]) -> EstadoHabitacion:
    valor = next(v for v in Valor if any(s.valor is v for s in sensores))
    iguales = [s for s in sensores if s.valor is valor]
    if valor is Valor.SIN_MOVIMIENTO:
        # Desde que se quedó quieto el último.
        desde, estimado = _ultimo(*(s.desde for s in iguales)), False
    elif any(s.desde is None for s in iguales):
        desde, estimado = None, False
    else:
        primero = min(iguales, key=lambda s: s.desde or 0)
        desde, estimado = primero.desde, primero.estimado
    return EstadoHabitacion(habitacion.id, habitacion.nombre, valor, desde, estimado)


class Estado:
    def __init__(
        self,
        leer: Callable[[], tuple[list[Habitacion], dict[str, Situacion]]],
        hora: Callable[[], int] = _ahora,
    ):
        self._leer, self._hora = leer, hora

    @property
    def hora(self) -> int:
        return self._hora()

    def habitaciones(self) -> list[EstadoHabitacion]:
        """Solo las que tienen sensor. Lanza DatosNoDisponibles si no se puede leer."""
        habitaciones, situaciones = self._leer()
        ahora = self._hora()
        return [
            estado_habitacion(
                h, [estado_sensor(s, situaciones.get(s.sensor_id), ahora) for s in h.sensores]
            )
            for h in habitaciones
        ]
