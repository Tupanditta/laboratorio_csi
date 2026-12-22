"""Lectura de `casa.db` y `eventos.db` para el histórico."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

from panel.comun.base import abrir_ajena
from panel.comun.casa import VERSION_CASA
from panel.comun.eventos import VERSION_EVENTOS


class HistoricoNoDisponible(Exception):
    pass


class Habitacion(NamedTuple):
    id: int
    nombre: str
    activa: bool


class Asignacion(NamedTuple):
    """Un sensor en una habitación, desde un instante hasta otro (None: ahí sigue)."""

    sensor_id: str
    habitacion_id: int
    desde: int
    hasta: int | None


class Evento(NamedTuple):
    id: str
    sensor_id: str
    inicio: int
    estimado: bool
    fin: int | None
    motivo_cierre: str | None


class Incidencia(NamedTuple):
    tipo: str
    instante: int


class Situacion(NamedTuple):
    """Último estado guardado de un sensor."""

    conectado: bool
    calibrando: bool | None
    movimiento: bool | None
    actualizado_en: int


class Posicion(NamedTuple):
    """Dónde se quedó la página anterior."""

    inicio: int
    evento_id: str


class Eventos:
    """Consultas sobre `eventos.db`. Todas ven los mismos datos."""

    def __init__(self, db: sqlite3.Connection):
        self._db = db

    def situaciones(self) -> dict[str, Situacion]:
        filas = self._db.execute(
            """SELECT sensor_id, conectado, calibrando, movimiento, actualizado_en
               FROM estado_sensor ORDER BY sensor_id"""
        )
        return {
            sensor: Situacion(bool(conectado), _booleano(cal), _booleano(mov), instante)
            for sensor, conectado, cal, mov, instante in filas
        }

    def movimientos(self, desde: int, hasta: int, tras: Posicion | None = None) -> Iterator[Evento]:
        """Los que coinciden con el periodo, del más reciente al más antiguo."""
        columnas = "id, sensor_id, inicio, inicio_estimado, fin, motivo_cierre"
        limite, limite_id = min(tras or Posicion(hasta, ""), Posicion(hasta, ""))
        yield from map(
            _evento,
            self._db.execute(
                f"""SELECT {columnas} FROM evento_movimiento
                    WHERE inicio >= ? AND inicio <= ? AND (inicio, id) < (?, ?)
                    ORDER BY inicio DESC, id DESC""",
                (desde, limite, limite, limite_id),
            ),
        )
        # Los de un sensor no se solapan: solo el último anterior puede llegar al periodo.
        anteriores = [
            fila
            for (sensor,) in self._db.execute("SELECT sensor_id FROM estado_sensor").fetchall()
            for fila in self._db.execute(
                f"""SELECT {columnas} FROM evento_movimiento
                    WHERE sensor_id = ? AND inicio < ? ORDER BY inicio DESC LIMIT 1""",
                (sensor, desde),
            )
        ]
        for evento in sorted(map(_evento, anteriores), key=lambda e: (e.inicio, e.id))[::-1]:
            sigue = evento.fin is None or evento.fin > desde
            if sigue and (evento.inicio, evento.id) < (limite, limite_id):
                yield evento

    def incidencias(self, sensor_id: str, desde: int, hasta: int) -> list[Incidencia]:
        """Las del periodo, más la anterior y la siguiente, en orden."""
        filas = self._db.execute(
            """SELECT tipo, instante FROM evento_sensor
               WHERE sensor_id = :sensor
                 AND instante >= coalesce((SELECT max(instante) FROM evento_sensor
                                           WHERE sensor_id = :sensor AND instante < :desde), 0)
                 AND instante <= coalesce((SELECT min(instante) FROM evento_sensor
                                           WHERE sensor_id = :sensor AND instante >= :hasta),
                                          :hasta)
               ORDER BY instante, id""",
            {"sensor": sensor_id, "desde": desde, "hasta": hasta},
        )
        return [Incidencia(*fila) for fila in filas]


def _evento(fila: tuple) -> Evento:
    identificador, sensor, inicio, estimado, fin, motivo = fila
    return Evento(identificador, sensor, inicio, bool(estimado), fin, motivo)


def _booleano(valor: int | None) -> bool | None:
    return None if valor is None else bool(valor)


class Archivo:
    def __init__(self, casa: Path, eventos: Path):
        self._casa, self._eventos = casa, eventos

    def habitaciones(self) -> list[Habitacion]:
        with _abrir(self._casa, VERSION_CASA) as db:
            filas = db.execute("SELECT id, nombre, activa FROM habitacion ORDER BY nombre, id")
            return [Habitacion(i, nombre, bool(activa)) for i, nombre, activa in filas]

    def asignaciones(self) -> tuple[list[Asignacion], set[str]]:
        """Todas las que ha habido, y qué sensores son de detección."""
        with _abrir(self._casa, VERSION_CASA) as db:
            asignaciones = db.execute(
                "SELECT sensor_id, habitacion_id, desde, hasta FROM asignacion ORDER BY desde"
            ).fetchall()
            deteccion = db.execute("SELECT id FROM sensor WHERE uso = 'deteccion'").fetchall()
        return [Asignacion(*fila) for fila in asignaciones], {i for (i,) in deteccion}

    @contextmanager
    def eventos(self) -> Iterator[Eventos]:
        with _abrir(self._eventos, VERSION_EVENTOS) as db:
            yield Eventos(db)


@contextmanager
def _abrir(ruta: Path, version: int) -> Iterator[sqlite3.Connection]:
    try:
        with abrir_ajena(ruta, version) as db:
            db.execute("BEGIN")
            yield db
    except (sqlite3.Error, OSError) as error:
        raise HistoricoNoDisponible(str(error)) from error
