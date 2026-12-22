"""Lectura de `eventos.db` para saber cuándo dio señal cada sensor."""

import sqlite3
from pathlib import Path
from typing import NamedTuple

from panel.comun.base import abrir_ajena
from panel.comun.eventos import VERSION_EVENTOS


class EventosIlegibles(Exception):
    pass


class Visto(NamedTuple):
    conectado: bool
    calibrando: bool | None
    movimiento: bool | None
    actualizado_en: int
    desconectado_en: int | None  # La última vez que dejó de dar datos


def leer_vistos(ruta: Path) -> dict[str, Visto]:
    try:
        with abrir_ajena(ruta, VERSION_EVENTOS) as db:
            filas = db.execute(
                """SELECT sensor_id, conectado, calibrando, movimiento, actualizado_en,
                          (SELECT instante FROM evento_sensor
                           WHERE sensor_id = e.sensor_id AND tipo = 'desconectado'
                           ORDER BY instante DESC LIMIT 1)
                   FROM estado_sensor e"""
            ).fetchall()
    except (sqlite3.Error, OSError) as error:
        raise EventosIlegibles(str(error)) from error
    return {
        sensor: Visto(bool(conectado), _booleano(calibrando), _booleano(movimiento), *instantes)
        for sensor, conectado, calibrando, movimiento, *instantes in filas
    }


def _booleano(valor: int | None) -> bool | None:
    return None if valor is None else bool(valor)
