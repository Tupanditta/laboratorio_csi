"""Lo que cada sección entrega al núcleo para que la publique."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from fastapi import APIRouter


class Papel(StrEnum):
    RESIDENTE = "residente"
    ADMINISTRADOR = "administrador"


@dataclass(frozen=True)
class Usuario:
    """Quien ha iniciado sesión. Las rutas lo encuentran en `request.state.usuario`."""

    id: int
    nombre: str
    papel: Papel

    def puede(self, necesario: Papel) -> bool:
        return self.papel is Papel.ADMINISTRADOR or self.papel is necesario


@dataclass(frozen=True)
class Seccion:
    """Las rutas se publican bajo `/api/<nombre>`. `papel` es el mínimo para usarlas.

    `arrancar` y `parar` son para lo que deba funcionar mientras el panel esté en marcha.
    """

    nombre: str
    rutas: APIRouter
    papel: Papel
    arrancar: Callable[[], None] | None = None
    parar: Callable[[], None] | None = None
