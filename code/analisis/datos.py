"""Lectura de `captura.db`, en modo solo lectura (RES-14)."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

VERSION_CAPTURA = 1  # Esquema que se sabe leer.


class SesionNoDisponible(Exception):
    pass


def lotes(base: Path, sesion_id: int) -> Iterator[tuple[str, int, bytes]]:
    """Sensor, instante y datos de cada lote de una sesión, en orden."""
    try:
        with closing(sqlite3.connect(f"{base.resolve().as_uri()}?mode=ro", uri=True)) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version != VERSION_CAPTURA:
                raise SesionNoDisponible(f"{base.name} tiene la versión {version}, desconocida")
            if not db.execute("SELECT 1 FROM sesion WHERE id = ?", (sesion_id,)).fetchone():
                raise SesionNoDisponible(f"No existe la sesión {sesion_id}")
            yield from db.execute(
                """SELECT sensor_id, recibido_en, datos FROM lote_csi
                   WHERE sesion_id = ? ORDER BY sensor_id, secuencia""",
                (sesion_id,),
            )
    except sqlite3.Error as error:
        raise SesionNoDisponible(f"No se puede leer {base}: {error}") from error
