"""Apertura, migración y transacciones de las bases SQLite del panel."""

import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

ESPERA_AJENA_MS = 1000


class BasePropia:
    """Base en la que escribe una sección.

    Abre una conexión por operación: la usan varios hilos y también la línea de órdenes.
    Cualquier fallo de SQLite o del disco se convierte en `error`.
    """

    def __init__(
        self,
        ruta: Path,
        migraciones: tuple[tuple[str, ...], ...],
        error: type[Exception],
        espera_ms: int = 5000,
    ):
        self._ruta = ruta
        self._migraciones = migraciones
        self._error = error
        self._espera_ms = espera_ms
        self._preparada = False
        self._cerrojo = threading.Lock()

    @contextmanager
    def _conexion(self, escribir: bool = False) -> Iterator[sqlite3.Connection]:
        """Dentro de una transacción si se va a escribir: o se guarda todo o nada."""
        try:
            with self._cerrojo:
                if not self._preparada:
                    self._preparar()
                    self._preparada = True
            with closing(self._abrir()) as db:
                if not escribir:
                    yield db
                    return
                with _transaccion(db):
                    yield db
        except (sqlite3.Error, OSError) as error:
            raise self._error(str(error)) from error

    def _abrir(self) -> sqlite3.Connection:
        # `rw` no crea el archivo: si alguien lo borra con el panel en marcha, falla.
        uri = f"{self._ruta.resolve().as_uri()}?mode=rw"
        db = sqlite3.connect(uri, uri=True, isolation_level=None)
        db.execute(f"PRAGMA busy_timeout = {int(self._espera_ms)}")
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def _preparar(self) -> None:
        self._ruta.parent.mkdir(parents=True, exist_ok=True)
        # Solo puede leerla el usuario que ejecuta el panel.
        os.close(os.open(self._ruta, os.O_RDWR | os.O_CREAT, 0o600))
        with closing(self._abrir()) as db:
            db.execute("PRAGMA journal_mode = WAL")
            version = _version(db)
            if 0 < version < len(self._migraciones):
                self._copiar(db, version)
            with _transaccion(db):
                # Se vuelve a leer: otro proceso puede haber migrado mientras tanto.
                version = _version(db)
                if version > len(self._migraciones):
                    raise sqlite3.DatabaseError(f"la versión {version} es demasiado moderna")
                for migracion in self._migraciones[version:]:
                    for sentencia in migracion:
                        db.execute(sentencia)
                db.execute(f"PRAGMA user_version = {len(self._migraciones)}")

    def _copiar(self, db: sqlite3.Connection, version: int) -> None:
        copia = self._ruta.with_name(f"{self._ruta.name}-copia-v{version}")
        os.close(os.open(copia, os.O_RDWR | os.O_CREAT, 0o600))
        with closing(sqlite3.connect(copia)) as destino:
            db.backup(destino)


@contextmanager
def abrir_ajena(ruta: Path, version: int) -> Iterator[sqlite3.Connection]:
    """Abre en solo lectura la base de otro módulo (RES-14), si tiene la versión esperada."""
    uri = f"{ruta.resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, isolation_level=None)) as db:
        db.execute(f"PRAGMA busy_timeout = {ESPERA_AJENA_MS}")
        if (encontrada := _version(db)) != version:
            raise sqlite3.DatabaseError(f"{ruta.name} tiene la versión {encontrada}, no {version}")
        yield db


@contextmanager
def _transaccion(db: sqlite3.Connection) -> Iterator[None]:
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def _version(db: sqlite3.Connection) -> int:
    return db.execute("PRAGMA user_version").fetchone()[0]
