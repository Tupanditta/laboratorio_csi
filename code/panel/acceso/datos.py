"""Acceso a `acceso.db`. Todo el SQL de la sección está aquí (base_datos.md, sección 9)."""

import sqlite3
from pathlib import Path
from typing import NamedTuple

from panel.comun.base import BasePropia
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


class Almacen(BasePropia):
    def __init__(self, ruta: Path, espera_ms: int = 5000):
        super().__init__(ruta, MIGRACIONES, AccesoNoDisponible, espera_ms)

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


def _cuenta(fila: tuple) -> Cuenta:
    identificador, nombre, papel, contrasena_hash, activa = fila
    return Cuenta(Usuario(identificador, nombre, Papel(papel)), contrasena_hash, bool(activa))


def _buscar(db: sqlite3.Connection, nombre: str) -> int:
    fila = db.execute("SELECT id FROM usuario WHERE nombre = ?", (nombre,)).fetchone()
    if fila is None:
        raise CuentaDesconocida(nombre)
    return fila[0]
