"""Acceso a `casa.db` y lectura de `eventos.db` (base_datos.md, secciones 4 y 5)."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from panel.comun.base import BasePropia, abrir_ajena

# Cada elemento es una versión del esquema. Las ya publicadas no se modifican: se añade otra.
MIGRACIONES: tuple[tuple[str, ...], ...] = (
    (
        """CREATE TABLE habitacion (
            id         INTEGER PRIMARY KEY,
            nombre     TEXT    NOT NULL UNIQUE,
            activa     INTEGER NOT NULL DEFAULT 1 CHECK (activa IN (0, 1)),
            plano_x     REAL CHECK (plano_x BETWEEN 0 AND 100),
            plano_y     REAL CHECK (plano_y BETWEEN 0 AND 100),
            plano_ancho REAL CHECK (plano_ancho > 0 AND plano_ancho <= 100),
            plano_alto  REAL CHECK (plano_alto > 0 AND plano_alto <= 100)
        )""",
        """CREATE TABLE sensor (
            id        TEXT    PRIMARY KEY,
            nombre    TEXT    NOT NULL,
            uso       TEXT    NOT NULL CHECK (uso IN ('deteccion', 'laboratorio')),
            antena    TEXT    NOT NULL CHECK (antena IN ('integrada', 'externa')),
            activo    INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
            creado_en INTEGER NOT NULL
        )""",
        """CREATE TABLE asignacion (
            id            INTEGER PRIMARY KEY,
            sensor_id     TEXT    NOT NULL REFERENCES sensor (id),
            habitacion_id INTEGER NOT NULL REFERENCES habitacion (id),
            desde         INTEGER NOT NULL,
            hasta         INTEGER,
            CHECK (hasta IS NULL OR hasta > desde)
        )""",
        "CREATE UNIQUE INDEX ux_asignacion_vigente ON asignacion (sensor_id) WHERE hasta IS NULL",
        "CREATE INDEX ix_asignacion_habitacion ON asignacion (habitacion_id, desde)",
    ),
)
VERSION_EVENTOS = 1  # Esquema de `eventos.db` que se sabe leer.


class CasaNoDisponible(Exception):
    """No se puede leer o escribir `casa.db`."""


class EventosNoDisponibles(Exception):
    """No se puede leer `eventos.db`."""


class Uso(StrEnum):
    DETECCION = "deteccion"
    LABORATORIO = "laboratorio"


class Antena(StrEnum):
    INTEGRADA = "integrada"
    EXTERNA = "externa"


@dataclass(frozen=True)
class Habitacion:
    id: int
    nombre: str
    activa: bool


@dataclass(frozen=True)
class Sensor:
    id: str
    nombre: str
    uso: Uso
    antena: Antena
    activo: bool
    habitacion_id: int | None  # Asignación vigente


@dataclass(frozen=True)
class SensorVisto:
    id: str
    conectado: bool
    actualizado_en: int


class Operaciones:
    """Consultas y cambios dentro de una misma transacción."""

    def __init__(self, db: sqlite3.Connection):
        self._db = db

    def habitaciones(self) -> list[Habitacion]:
        filas = self._db.execute("SELECT id, nombre, activa FROM habitacion ORDER BY nombre, id")
        return [Habitacion(i, nombre, bool(activa)) for i, nombre, activa in filas]

    def sensores(self) -> list[Sensor]:
        filas = self._db.execute(
            """SELECT s.id, s.nombre, s.uso, s.antena, s.activo, a.habitacion_id
               FROM sensor s LEFT JOIN asignacion a ON a.sensor_id = s.id AND a.hasta IS NULL
               ORDER BY s.nombre, s.id"""
        )
        return [
            Sensor(i, nombre, Uso(uso), Antena(antena), bool(activo), habitacion)
            for i, nombre, uso, antena, activo, habitacion in filas
        ]

    def crear_habitacion(self, nombre: str) -> int:
        identificador = self._db.execute(
            "INSERT INTO habitacion (nombre) VALUES (?)", (nombre,)
        ).lastrowid
        assert identificador is not None
        return identificador

    def guardar_habitacion(self, habitacion: Habitacion) -> None:
        self._db.execute(
            "UPDATE habitacion SET nombre = ?, activa = ? WHERE id = ?",
            (habitacion.nombre, habitacion.activa, habitacion.id),
        )

    def crear_sensor(self, sensor: Sensor, ahora: int) -> None:
        self._db.execute(
            "INSERT INTO sensor (id, nombre, uso, antena, creado_en) VALUES (?, ?, ?, ?, ?)",
            (sensor.id, sensor.nombre, sensor.uso, sensor.antena, ahora),
        )

    def guardar_sensor(self, sensor: Sensor) -> None:
        self._db.execute(
            "UPDATE sensor SET nombre = ?, uso = ?, antena = ?, activo = ? WHERE id = ?",
            (sensor.nombre, sensor.uso, sensor.antena, sensor.activo, sensor.id),
        )

    def ultimo_cambio(self, sensor_id: str) -> int | None:
        """Instante en que empezó o terminó su última asignación."""
        return self._db.execute(
            "SELECT max(coalesce(hasta, desde)) FROM asignacion WHERE sensor_id = ?", (sensor_id,)
        ).fetchone()[0]

    def abrir_asignacion(self, sensor_id: str, habitacion_id: int, desde: int) -> None:
        self._db.execute(
            "INSERT INTO asignacion (sensor_id, habitacion_id, desde) VALUES (?, ?, ?)",
            (sensor_id, habitacion_id, desde),
        )

    def cerrar_asignacion(self, sensor_id: str, hasta: int) -> None:
        self._db.execute(
            "UPDATE asignacion SET hasta = ? WHERE sensor_id = ? AND hasta IS NULL",
            (hasta, sensor_id),
        )


class Almacen(BasePropia):
    def __init__(self, ruta: Path, espera_ms: int = 5000):
        super().__init__(ruta, MIGRACIONES, CasaNoDisponible, espera_ms)

    @contextmanager
    def leer(self) -> Iterator[Operaciones]:
        with self._conexion() as db:
            db.execute("BEGIN")  # Todas las consultas ven los mismos datos.
            yield Operaciones(db)

    @contextmanager
    def cambiar(self) -> Iterator[Operaciones]:
        """Guarda todos los cambios al terminar, o ninguno si hay un error."""
        with self._conexion(escribir=True) as db:
            yield Operaciones(db)


class SensoresVistos:
    """Sensores de los que `ingesta` ha recibido algo."""

    def __init__(self, ruta: Path):
        self._ruta = ruta

    def leer(self) -> list[SensorVisto]:
        try:
            with abrir_ajena(self._ruta, VERSION_EVENTOS) as db:
                filas = db.execute(
                    "SELECT sensor_id, conectado, actualizado_en FROM estado_sensor ORDER BY 1"
                ).fetchall()
        except (sqlite3.Error, OSError) as error:
            raise EventosNoDisponibles(str(error)) from error
        return [SensorVisto(i, bool(conectado), instante) for i, conectado, instante in filas]
