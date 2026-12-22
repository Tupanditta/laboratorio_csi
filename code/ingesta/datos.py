"""Acceso a `eventos.db`. Todo el SQL de la ingesta está aquí (base_datos.md, sección 5)."""

import sqlite3
from collections.abc import Iterable
from contextlib import closing, contextmanager
from pathlib import Path

from ingesta.logica import (
    Cambio,
    EstadoCambiado,
    EventoAbierto,
    EventoActualizado,
    EventoCerrado,
    IncidenciaRegistrada,
    SensorGuardado,
)

# Cada elemento es una versión del esquema. Las ya publicadas no se modifican: se añade otra.
MIGRACIONES: tuple[tuple[str, ...], ...] = (
    (
        """CREATE TABLE estado_sensor (
            sensor_id      TEXT    PRIMARY KEY,
            conectado      INTEGER NOT NULL CHECK (conectado IN (0, 1)),
            calibrando     INTEGER CHECK (calibrando IN (0, 1)),
            movimiento     INTEGER CHECK (movimiento IN (0, 1)),
            puntuacion     REAL    CHECK (puntuacion BETWEEN 0 AND 1),
            actualizado_en INTEGER NOT NULL
        )""",
        """CREATE TABLE evento_movimiento (
            id               TEXT    PRIMARY KEY,
            sensor_id        TEXT    NOT NULL,
            inicio           INTEGER NOT NULL,
            inicio_estimado  INTEGER NOT NULL DEFAULT 0 CHECK (inicio_estimado IN (0, 1)),
            fin              INTEGER,
            motivo_cierre    TEXT CHECK (motivo_cierre IN
                                 ('normal', 'sin_conexion', 'calibracion', 'recuperacion')),
            puntuacion_media REAL CHECK (puntuacion_media BETWEEN 0 AND 1),
            puntuacion_max   REAL CHECK (puntuacion_max BETWEEN 0 AND 1),
            algoritmo        TEXT,
            CHECK (fin IS NULL OR fin >= inicio),
            CHECK ((fin IS NULL) = (motivo_cierre IS NULL))
        )""",
        "CREATE UNIQUE INDEX ux_evento_en_curso ON evento_movimiento (sensor_id) WHERE fin IS NULL",
        "CREATE INDEX ix_evento_sensor_inicio ON evento_movimiento (sensor_id, inicio)",
        "CREATE INDEX ix_evento_inicio ON evento_movimiento (inicio)",
        """CREATE TABLE evento_sensor (
            id        INTEGER PRIMARY KEY,
            sensor_id TEXT    NOT NULL,
            tipo      TEXT    NOT NULL CHECK (tipo IN
                          ('conectado', 'desconectado', 'calibracion_inicio', 'calibracion_fin')),
            instante  INTEGER NOT NULL
        )""",
        "CREATE INDEX ix_evento_sensor_instante ON evento_sensor (sensor_id, instante)",
    ),
)


class ErrorDeEsquema(Exception):
    pass


def _booleano(valor: int | None) -> bool | None:
    return None if valor is None else bool(valor)


class Almacen:
    """Una conexión a la base. La puede usar otro hilo, pero nunca dos a la vez."""

    def __init__(self, ruta: Path, espera_ms: int = 5000):
        ruta.parent.mkdir(parents=True, exist_ok=True)
        self._ruta = ruta
        self._db = sqlite3.connect(ruta, isolation_level=None, check_same_thread=False)
        self._db.execute(f"PRAGMA busy_timeout = {int(espera_ms)}")
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA foreign_keys = ON")
        self._migrar()

    def _migrar(self) -> None:
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRACIONES):
            raise ErrorDeEsquema(
                f"{self._ruta} tiene la versión {version} y este programa conoce hasta la "
                f"{len(MIGRACIONES)}"
            )
        if 0 < version < len(MIGRACIONES):
            copia = self._ruta.with_name(f"{self._ruta.name}-copia-v{version}")
            with closing(sqlite3.connect(copia)) as destino:
                self._db.backup(destino)
        for numero in range(version, len(MIGRACIONES)):
            with self._transaccion():
                for sentencia in MIGRACIONES[numero]:
                    self._db.execute(sentencia)
                self._db.execute(f"PRAGMA user_version = {numero + 1}")

    @contextmanager
    def _transaccion(self):
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def cargar(self) -> list[SensorGuardado]:
        # Parte de los eventos además de los estados, por si faltara la fila de estado.
        filas = self._db.execute(
            """SELECT s.sensor_id, coalesce(e.conectado, 0), e.calibrando,
                      coalesce(e.actualizado_en, m.inicio),
                      m.id, coalesce(m.inicio, 0), m.puntuacion_media, m.puntuacion_max,
                      e.movimiento,
                      (SELECT tipo = 'conectado' FROM evento_sensor
                       WHERE sensor_id = s.sensor_id AND tipo IN ('conectado', 'desconectado')
                       ORDER BY instante DESC, id DESC LIMIT 1)
               FROM (SELECT sensor_id FROM estado_sensor
                     UNION SELECT sensor_id FROM evento_movimiento WHERE fin IS NULL) s
               LEFT JOIN estado_sensor e ON e.sensor_id = s.sensor_id
               LEFT JOIN evento_movimiento m ON m.sensor_id = s.sensor_id AND m.fin IS NULL
               ORDER BY s.sensor_id"""
        ).fetchall()
        return [
            SensorGuardado(
                sensor, bool(conectado), _booleano(calibrando), *resto,
                _booleano(movimiento), _booleano(registrada),
            )
            for sensor, conectado, calibrando, *resto, movimiento, registrada in filas
        ]  # fmt: skip

    def aplicar(self, cambios: Iterable[Cambio]) -> None:
        """Guarda todos los cambios o ninguno. Repetirlos no duplica eventos."""
        with self._transaccion():
            for cambio in cambios:
                self._aplicar(cambio)

    def _aplicar(self, cambio: Cambio) -> None:
        match cambio:
            case EstadoCambiado():
                self._db.execute(
                    """INSERT INTO estado_sensor VALUES (?, ?, ?, ?, ?, ?)
                       ON CONFLICT (sensor_id) DO UPDATE SET
                           conectado = excluded.conectado, calibrando = excluded.calibrando,
                           movimiento = excluded.movimiento, puntuacion = excluded.puntuacion,
                           actualizado_en = excluded.actualizado_en""",
                    (
                        cambio.sensor_id,
                        cambio.conectado,
                        cambio.calibrando,
                        cambio.movimiento,
                        cambio.puntuacion,
                        cambio.instante,
                    ),
                )
            case EventoAbierto():
                self._db.execute(
                    """INSERT INTO evento_movimiento (id, sensor_id, inicio, inicio_estimado)
                       VALUES (?, ?, ?, ?) ON CONFLICT (id) DO NOTHING""",
                    (cambio.evento_id, cambio.sensor_id, cambio.inicio, cambio.estimado),
                )
            case EventoActualizado():
                self._db.execute(
                    """UPDATE evento_movimiento SET puntuacion_media = ?, puntuacion_max = ?
                       WHERE id = ? AND fin IS NULL""",
                    (cambio.media, cambio.maxima, cambio.evento_id),
                )
            case EventoCerrado():
                self._db.execute(
                    """UPDATE evento_movimiento SET fin = ?, motivo_cierre = ?,
                           puntuacion_media = ?, puntuacion_max = ?
                       WHERE id = ? AND fin IS NULL""",
                    (cambio.fin, cambio.motivo, cambio.media, cambio.maxima, cambio.evento_id),
                )
            case IncidenciaRegistrada():
                self._db.execute(
                    "INSERT INTO evento_sensor (sensor_id, tipo, instante) VALUES (?, ?, ?)",
                    (cambio.sensor_id, cambio.tipo, cambio.instante),
                )

    def borrar_anteriores(self, limite: int, maximo: int = 500) -> int:
        """Borra un lote de eventos caducados (RF-12) y devuelve cuántos."""
        with self._transaccion():
            borrados = 0
            for tabla, columna in (("evento_movimiento", "fin"), ("evento_sensor", "instante")):
                borrados += self._db.execute(
                    f"""DELETE FROM {tabla} WHERE rowid IN
                        (SELECT rowid FROM {tabla} WHERE {columna} < ? LIMIT ?)""",
                    (limite, maximo),
                ).rowcount
        return borrados

    def cerrar(self) -> None:
        self._db.close()
