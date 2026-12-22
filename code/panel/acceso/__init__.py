"""Inicio y cierre de sesión, cuentas y permisos (CU-13 y CU-14)."""

from pathlib import Path

from panel.acceso.datos import AccesoNoDisponible, Almacen
from panel.acceso.logica import Acceso as _Logica
from panel.acceso.rutas import COOKIE, crear_rutas
from panel.comun.seccion import Usuario

__all__ = ["COOKIE", "Acceso", "AccesoNoDisponible", "crear_acceso"]


class Acceso:
    """Lo que el núcleo necesita de esta sección."""

    def __init__(self, logica: _Logica):
        self._logica = logica
        self.rutas = crear_rutas(logica)

    def identificar(self, token: str) -> Usuario | None:
        return self._logica.identificar(token)


def crear_acceso(datos: Path) -> Acceso:
    return Acceso(_Logica(Almacen(datos / "acceso.db")))
