"""Habitaciones, sensores y asignaciones (CU-05)."""

from panel.comun.seccion import Papel, Seccion
from panel.config import Config
from panel.configuracion.datos import Almacen, SensoresVistos
from panel.configuracion.logica import Casa
from panel.configuracion.rutas import crear_rutas


def crear(config: Config) -> Seccion:
    casa = Casa(Almacen(config.datos / "casa.db"), SensoresVistos(config.datos / "eventos.db"))
    return Seccion("configuracion", crear_rutas(casa), Papel.ADMINISTRADOR)
