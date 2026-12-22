"""Habitaciones, sensores y asignaciones (CU-05)."""

import logging

from panel.comun.seccion import Papel, Seccion
from panel.config import Config
from panel.configuracion.datos import Almacen, CasaNoDisponible, SensoresVistos
from panel.configuracion.logica import Casa
from panel.configuracion.rutas import crear_rutas

registro = logging.getLogger("panel")


def crear(config: Config) -> Seccion:
    almacen = Almacen(config.datos / "casa.db")

    def preparar() -> None:
        """Crea la base, para que las demás secciones la encuentren aunque esté vacía."""
        try:
            with almacen.leer():
                pass
        except CasaNoDisponible as error:
            registro.error("No se puede abrir casa.db: %s", error)

    casa = Casa(almacen, SensoresVistos(config.datos / "eventos.db"))
    return Seccion("configuracion", crear_rutas(casa), Papel.ADMINISTRADOR, arrancar=preparar)
