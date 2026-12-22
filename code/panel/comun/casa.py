"""Lectura de `casa.db` para las secciones que no la gestionan."""

import sqlite3
from pathlib import Path
from typing import NamedTuple

from panel.comun.base import abrir_ajena

VERSION_CASA = 1


class CasaIlegible(Exception):
    pass


class SensorDeCasa(NamedTuple):
    nombre: str
    antena: str
    habitacion: str | None
    uso: str


def sensores_activos(ruta: Path) -> dict[str, SensorDeCasa]:
    """Por identificador, con la habitación en la que están ahora."""
    try:
        with abrir_ajena(ruta, VERSION_CASA) as db:
            filas = db.execute(
                """SELECT s.id, s.nombre, s.antena, h.nombre, s.uso
                   FROM sensor s
                   LEFT JOIN asignacion a ON a.sensor_id = s.id AND a.hasta IS NULL
                   LEFT JOIN habitacion h ON h.id = a.habitacion_id
                   WHERE s.activo = 1"""
            ).fetchall()
    except (sqlite3.Error, OSError) as error:
        raise CasaIlegible(str(error)) from error
    return {identificador: SensorDeCasa(*resto) for identificador, *resto in filas}
