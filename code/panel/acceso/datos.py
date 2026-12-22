"""Acceso a `acceso.db`. Todo el SQL de la sección está aquí (base_datos.md, sección 9)."""

import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import NamedTuple

from panel.comun.seccion import Papel, Usuario

# Cada elemento es una versión del esquema. Las ya publicadas no se modifican: se añade otra.
MIGRACIONES: tuple[tuple[str, ...], ...] = (
    (
        """CREATE TABLE usuario (
            id              INTEGER PRIMARY KEY,
            nombre          TEXT    NOT NULL UNIQUE COLLATE NOCASE,
            papel           TEXT    NOT NULL CHECK (papel IN ('residente', 'administrador')),
            contrasena_hash TEXT    NOT NULL,
            activo          INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
            creado_en       INTEGER NOT NULL
        )""",
        """CREATE TABLE sesion (
            token_hash TEXT    PRIMARY KEY,
            usuario_id INTEGER NOT NULL REFERENCES usuario (id) ON DELETE CASCADE,
            creada_en  INTEGER NOT NULL
        )""",
        "CREATE INDEX ix_sesion_usuario ON sesion (usuario_id)",
        """CREATE TABLE intento_fallido (
            id       INTEGER PRIMARY KEY,
            nombre   TEXT    NOT NULL COLLATE NOCASE,
            origen   TEXT    NOT NULL,
            instante INTEGER NOT NULL
        )""",
        "CREATE INDEX ix_intento ON intento_fallido (nombre, origen, instante)",
    ),
)


class AccesoNoDisponible(Exception):
    """No se puede leer o escribir `acceso.db`. Mientras dure, no entra nadie."""


class NombreRepetido(Exception):
    pass


class CuentaDesconocida(Exception):
    pass


class UltimoAdministrador(Exception):
    pass


class Cuenta(NamedTuple):
    usuario: Usuario
    contrasena_hash: str
    activa: bool


class Almacen:
    """Abre una conexión por operación: la usan varios hilos y también la línea de órdenes."""

    def __init__(self, ruta: Path, espera_ms: int = 5000):
        self._ruta = ruta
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
            raise AccesoNoDisponible(str(error)) from error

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
            if 0 < version < len(MIGRACIONES):
                self._copiar(db, version)
            with _transaccion(db):
                # Se vuelve a leer: otro proceso puede haber migrado mientras tanto.
                version = _version(db)
                if version > len(MIGRACIONES):
                    raise sqlite3.DatabaseError(f"la versión {version} es demasiado moderna")
                for migracion in MIGRACIONES[version:]:
                    for sentencia in migracion:
                        db.execute(sentencia)
                db.execute(f"PRAGMA user_version = {len(MIGRACIONES)}")

    def _copiar(self, db: sqlite3.Connection, version: int) -> None:
        copia = self._ruta.with_name(f"{self._ruta.name}-copia-v{version}")
        os.close(os.open(copia, os.O_RDWR | os.O_CREAT, 0o600))
        with closing(sqlite3.connect(copia)) as destino:
            db.backup(destino)

    # --- Cuentas ---

    def crear_cuenta(self, nombre: str, papel: Papel, contrasena_hash: str, ahora: int) -> None:
        with self._conexion(escribir=True) as db:
            creada = db.execute(
                """INSERT INTO usuario (nombre, papel, contrasena_hash, creado_en)
                   VALUES (?, ?, ?, ?) ON CONFLICT (nombre) DO NOTHING""",
                (nombre, papel, contrasena_hash, ahora),
            ).rowcount
            if not creada:
                raise NombreRepetido(nombre)

    def cuenta(self, nombre: str) -> Cuenta | None:
        with self._conexion() as db:
            fila = db.execute(
                "SELECT id, nombre, papel, contrasena_hash, activo FROM usuario WHERE nombre = ?",
                (nombre,),
            ).fetchone()
        return _cuenta(fila) if fila else None

    def cuentas(self) -> list[Cuenta]:
        with self._conexion() as db:
            filas = db.execute(
                "SELECT id, nombre, papel, contrasena_hash, activo FROM usuario ORDER BY nombre"
            ).fetchall()
        return [_cuenta(fila) for fila in filas]

    def cambiar_contrasena(self, nombre: str, contrasena_hash: str) -> None:
        """Cierra también todas las sesiones de la cuenta."""
        with self._conexion(escribir=True) as db:
            usuario_id = _buscar(db, nombre)
            db.execute(
                "UPDATE usuario SET contrasena_hash = ? WHERE id = ?", (contrasena_hash, usuario_id)
            )
            db.execute("DELETE FROM sesion WHERE usuario_id = ?", (usuario_id,))

    def desactivar(self, nombre: str) -> None:
        """Cierra también todas las sesiones de la cuenta."""
        with self._conexion(escribir=True) as db:
            usuario_id = _buscar(db, nombre)
            (quedan,) = db.execute(
                """SELECT count(*) FROM usuario
                   WHERE papel = 'administrador' AND activo = 1 AND id <> ?""",
                (usuario_id,),
            ).fetchone()
            (es_administrador,) = db.execute(
                "SELECT papel = 'administrador' AND activo = 1 FROM usuario WHERE id = ?",
                (usuario_id,),
            ).fetchone()
            if es_administrador and not quedan:
                raise UltimoAdministrador(nombre)
            db.execute("UPDATE usuario SET activo = 0 WHERE id = ?", (usuario_id,))
            db.execute("DELETE FROM sesion WHERE usuario_id = ?", (usuario_id,))

    def activar(self, nombre: str) -> None:
        with self._conexion(escribir=True) as db:
            db.execute("UPDATE usuario SET activo = 1 WHERE id = ?", (_buscar(db, nombre),))

    # --- Sesiones ---

    def abrir_sesion(
        self, cuenta: Cuenta, token_hash: str, ahora: int, caducadas_antes_de: int
    ) -> bool:
        """Falso si la cuenta ha cambiado mientras se comprobaba la contraseña."""
        with self._conexion(escribir=True) as db:
            db.execute("DELETE FROM sesion WHERE creada_en <= ?", (caducadas_antes_de,))
            return bool(
                db.execute(
                    """INSERT INTO sesion (token_hash, usuario_id, creada_en)
                       SELECT ?, id, ? FROM usuario
                       WHERE id = ? AND activo = 1 AND contrasena_hash = ?""",
                    (token_hash, ahora, cuenta.usuario.id, cuenta.contrasena_hash),
                ).rowcount
            )

    def usuario_de_sesion(self, token_hash: str, caducadas_antes_de: int) -> Usuario | None:
        with self._conexion() as db:
            fila = db.execute(
                """SELECT u.id, u.nombre, u.papel
                   FROM sesion s JOIN usuario u ON u.id = s.usuario_id
                   WHERE s.token_hash = ? AND s.creada_en > ? AND u.activo = 1""",
                (token_hash, caducadas_antes_de),
            ).fetchone()
        return Usuario(fila[0], fila[1], Papel(fila[2])) if fila else None

    def cerrar_sesion(self, token_hash: str) -> None:
        with self._conexion(escribir=True) as db:
            db.execute("DELETE FROM sesion WHERE token_hash = ?", (token_hash,))

    # --- Intentos fallidos ---

    def anotar_intento(
        self, nombre: str, origen: str, ahora: int, maximo: int, ventana_ms: int, borrar_antes: int
    ) -> int | None:
        """Anota un intento y devuelve su identificador, o None si ya hay demasiados.

        Se anota antes de comprobar la contraseña y se borra si acierta. Así, muchos
        intentos a la vez no pueden pasar todos antes de que cuente el primero.
        """
        with self._conexion(escribir=True) as db:
            db.execute("DELETE FROM intento_fallido WHERE instante < ?", (borrar_antes,))
            ultimos = db.execute(
                """SELECT instante FROM intento_fallido WHERE nombre = ? AND origen = ?
                   ORDER BY instante DESC LIMIT ?""",
                (nombre, origen, maximo),
            ).fetchall()
            if len(ultimos) == maximo:
                ultimo, primero = ultimos[0][0], ultimos[-1][0]
                # El bloqueo cuenta desde el último fallo, no desde el primero.
                if ultimo - primero <= ventana_ms and ahora - ultimo < ventana_ms:
                    return None
            return db.execute(
                "INSERT INTO intento_fallido (nombre, origen, instante) VALUES (?, ?, ?)",
                (nombre, origen, ahora),
            ).lastrowid

    def borrar_intentos(self, nombre: str, origen: str) -> None:
        with self._conexion(escribir=True) as db:
            db.execute(
                "DELETE FROM intento_fallido WHERE nombre = ? AND origen = ?", (nombre, origen)
            )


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


def _cuenta(fila: tuple) -> Cuenta:
    identificador, nombre, papel, contrasena_hash, activa = fila
    return Cuenta(Usuario(identificador, nombre, Papel(papel)), contrasena_hash, bool(activa))


def _buscar(db: sqlite3.Connection, nombre: str) -> int:
    fila = db.execute("SELECT id FROM usuario WHERE nombre = ?", (nombre,)).fetchone()
    if fila is None:
        raise CuentaDesconocida(nombre)
    return fila[0]
