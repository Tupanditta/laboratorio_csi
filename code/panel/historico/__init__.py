"""Movimientos pasados e intervalos sin datos (CU-04)."""

from panel.comun.seccion import Papel, Seccion
from panel.config import Config
from panel.historico.datos import Archivo
from panel.historico.logica import Historico
from panel.historico.rutas import crear_rutas


def crear(config: Config) -> Seccion:
    archivo = Archivo(config.datos / "casa.db", config.datos / "eventos.db")
    return Seccion("historico", crear_rutas(Historico(archivo)), Papel.RESIDENTE)
