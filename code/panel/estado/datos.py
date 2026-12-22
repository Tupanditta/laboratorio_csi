"""Lectura de `casa.db` y `eventos.db` para saber cómo está cada habitación."""

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from panel.comun.base import abrir_ajena
from panel.comun.casa import VERSION_CASA
from panel.comun.eventos import VERSION_EVENTOS


class DatosNoDisponibles(Exception):
    pass


@dataclass(frozen=True)
class SensorAsignado:
    sensor_id: str
    desde: int


@dataclass(frozen=True)
class Habitacion:
    id: int
    nombre: str
    sensores: tuple[SensorAsignado, ...]


@dataclass(frozen=True)
class Situacion:
    """Último estado guardado de un sensor. None es «desconocido» o «nunca»."""

    conectado: bool
    calibrando: bool | None
    movimiento: bool | None
    actualizado_en: int
    evento_inicio: int | None = None  # Del movimiento en curso
    evento_estimado: bool = False
    ultimo_fin: int | None = None  # Del último movimiento terminado
    ultima_incidencia: int | None = None  # Conexión, desconexión o calibración


class Lector:
    def __init__(self, casa: Path, eventos: Path):
        self._casa, self._eventos = casa, eventos

    def leer(self) -> tuple[list[Habitacion], dict[str, Situacion]]:
        try:
            return self._habitaciones(), self._situaciones()
        except (sqlite3.Error, OSError) as error:
            raise DatosNoDisponibles(str(error)) from error

    def _habitaciones(self) -> list[Habitacion]:
        """Las que tienen algún sensor de detección. El de laboratorio no la cubre."""
        with abrir_ajena(self._casa, VERSION_CASA) as db:
            filas = db.execute(
                """SELECT h.id, h.nombre, s.id, a.desde
                   FROM habitacion h
                   JOIN asignacion a ON a.habitacion_id = h.id AND a.hasta IS NULL
                   JOIN sensor s ON s.id = a.sensor_id
                   WHERE h.activa = 1 AND s.activo = 1 AND s.uso = 'deteccion'
                   ORDER BY h.nombre, h.id, s.id"""
            ).fetchall()
        sensores: dict[tuple[int, str], list[SensorAsignado]] = {}
        for habitacion_id, nombre, sensor_id, desde in filas:
            sensores.setdefault((habitacion_id, nombre), []).append(
                SensorAsignado(sensor_id, desde)
            )
        return [Habitacion(*habitacion, tuple(s)) for habitacion, s in sensores.items()]

    def _situaciones(self) -> dict[str, Situacion]:
        with abrir_ajena(self._eventos, VERSION_EVENTOS) as db:
            filas = db.execute(
                """SELECT e.sensor_id, e.conectado, e.calibrando, e.movimiento, e.actualizado_en,
                          m.inicio, coalesce(m.inicio_estimado, 0),
                          (SELECT fin FROM evento_movimiento
                           WHERE sensor_id = e.sensor_id AND fin IS NOT NULL
                           ORDER BY inicio DESC LIMIT 1),
                          (SELECT max(instante) FROM evento_sensor WHERE sensor_id = e.sensor_id)
                   FROM estado_sensor e
                   LEFT JOIN evento_movimiento m ON m.sensor_id = e.sensor_id AND m.fin IS NULL"""
            ).fetchall()
        return {
            sensor_id: Situacion(
                bool(conectado), _booleano(calibrando), _booleano(movimiento),
                actualizado_en, inicio, bool(estimado), fin, incidencia,
            )
            for sensor_id, conectado, calibrando, movimiento, actualizado_en,
                inicio, estimado, fin, incidencia in filas
        }  # fmt: skip


def _booleano(valor: int | None) -> bool | None:
    return None if valor is None else bool(valor)
