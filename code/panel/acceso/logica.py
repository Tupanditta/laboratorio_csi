"""Reglas de acceso: contraseñas, sesiones y límite de intentos."""

import hashlib
import re
import secrets
import threading
import time
import unicodedata
from collections.abc import Callable

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError

from panel.acceso.datos import AccesoNoDisponible, Almacen, Cuenta
from panel.comun.seccion import Papel, Usuario

MINUTO_MS = 60_000
DIA_MS = 24 * 60 * MINUTO_MS
SESION_MS = 30 * DIA_MS  # RNF-23
MAX_INTENTOS = 5  # RNF-22
VENTANA_MS = 15 * MINUTO_MS
CONSERVAR_INTENTOS_MS = DIA_MS

LONGITUD_MINIMA = 10  # RNF-25
LONGITUD_MAXIMA = 256
_NOMBRE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,31}", re.ASCII)

# Cada comprobación ocupa unos 64 MB durante un instante. El límite evita que muchos
# intentos a la vez dejen sin memoria al servidor.
COMPROBACIONES_A_LA_VEZ = 2
ESPERA_TURNO_S = 5


class CredencialesIncorrectas(Exception):
    pass


class DemasiadosIntentos(Exception):
    pass


class DatoNoValido(ValueError):
    pass


def _normalizar(contrasena: str) -> str:
    # Una misma «ñ» se puede escribir de dos formas según el dispositivo.
    return unicodedata.normalize("NFC", contrasena)


def defectos(contrasena: str) -> list[str]:
    """Condiciones de RNF-25 que no se cumplen."""
    contrasena = _normalizar(contrasena)
    condiciones = [
        (len(contrasena) >= LONGITUD_MINIMA, f"tener al menos {LONGITUD_MINIMA} caracteres"),
        (len(contrasena) <= LONGITUD_MAXIMA, f"tener como mucho {LONGITUD_MAXIMA} caracteres"),
        (any(c.islower() for c in contrasena), "tener una minúscula"),
        (any(c.isupper() for c in contrasena), "tener una mayúscula"),
        (
            any(c.isprintable() and not c.isalnum() and not c.isspace() for c in contrasena),
            "tener un carácter especial",
        ),
        (not any(c.isspace() for c in contrasena), "no tener espacios"),
    ]
    return [texto for cumple, texto in condiciones if not cumple]


def _huella(token: str) -> str:
    # Basta un hash rápido: el token es aleatorio y no se puede adivinar probando.
    return hashlib.sha256(token.encode()).hexdigest()


def _ahora() -> int:
    return time.time_ns() // 1_000_000


class Acceso:
    def __init__(
        self,
        almacen: Almacen,
        hora: Callable[[], int] = _ahora,
        cifrador: PasswordHasher | None = None,
    ):
        self._almacen = almacen
        self._hora = hora
        self._cifrador = cifrador or PasswordHasher()  # Argon2id
        self._turno = threading.BoundedSemaphore(COMPROBACIONES_A_LA_VEZ)
        # Se comprueba contra este si la cuenta no existe, para tardar lo mismo.
        self._hash_de_nadie = self._cifrador.hash(secrets.token_urlsafe(32))

    # --- Sesiones ---

    def entrar(self, nombre: str, contrasena: str, origen: str) -> tuple[Usuario, str]:
        """Devuelve el usuario y el token de su nueva sesión."""
        ahora = self._hora()
        intento = self._almacen.anotar_intento(
            nombre, origen, ahora, MAX_INTENTOS, VENTANA_MS, ahora - CONSERVAR_INTENTOS_MS
        )
        if intento is None:
            raise DemasiadosIntentos
        cuenta = self._almacen.cuenta(nombre)
        if not self._coincide(cuenta, contrasena):
            raise CredencialesIncorrectas
        assert cuenta is not None
        token = secrets.token_urlsafe(32)
        if not self._almacen.abrir_sesion(cuenta, _huella(token), ahora, ahora - SESION_MS):
            raise CredencialesIncorrectas
        self._almacen.borrar_intentos(nombre, origen)
        return cuenta.usuario, token

    def _coincide(self, cuenta: Cuenta | None, contrasena: str) -> bool:
        if not self._turno.acquire(timeout=ESPERA_TURNO_S):
            raise AccesoNoDisponible("demasiadas comprobaciones a la vez")
        try:
            guardado = cuenta.contrasena_hash if cuenta else self._hash_de_nadie
            self._cifrador.verify(guardado, _normalizar(contrasena))
        except (Argon2Error, InvalidHashError):
            return False
        finally:
            self._turno.release()
        return cuenta is not None and cuenta.activa

    def identificar(self, token: str) -> Usuario | None:
        return self._almacen.usuario_de_sesion(_huella(token), self._hora() - SESION_MS)

    def salir(self, token: str) -> None:
        self._almacen.cerrar_sesion(_huella(token))

    # --- Cuentas ---

    def crear_cuenta(self, nombre: str, papel: Papel, contrasena: str) -> None:
        self.comprobar_nombre(nombre)
        self._almacen.crear_cuenta(nombre, papel, self._cifrar(contrasena), self._hora())

    def cambiar_contrasena(self, nombre: str, contrasena: str) -> None:
        self._almacen.cambiar_contrasena(nombre, self._cifrar(contrasena))

    def desactivar(self, nombre: str) -> None:
        self._almacen.desactivar(nombre)

    def activar(self, nombre: str) -> None:
        self._almacen.activar(nombre)

    def cuentas(self) -> list[Cuenta]:
        return self._almacen.cuentas()

    def existe(self, nombre: str) -> bool:
        return self._almacen.cuenta(nombre) is not None

    @staticmethod
    def comprobar_nombre(nombre: str) -> None:
        if not _NOMBRE.fullmatch(nombre):
            raise DatoNoValido(
                "El nombre admite hasta 32 letras sin tildes, números, puntos y guiones"
            )

    def _cifrar(self, contrasena: str) -> str:
        if faltan := defectos(contrasena):
            raise DatoNoValido(f"La contraseña debe {', '.join(faltan)}")
        return self._cifrador.hash(_normalizar(contrasena))
