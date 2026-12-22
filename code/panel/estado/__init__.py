"""En qué habitaciones hay movimiento ahora (CU-03)."""

from panel.comun.seccion import Papel, Seccion
from panel.config import Config
from panel.estado.datos import Lector
from panel.estado.logica import Estado
from panel.estado.rutas import crear_rutas


def crear(config: Config) -> Seccion:
    lector = Lector(config.datos / "casa.db", config.datos / "eventos.db")
    return Seccion("estado", crear_rutas(Estado(lector.leer)), Papel.RESIDENTE)
