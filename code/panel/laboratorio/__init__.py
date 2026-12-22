"""Lecturas, pasos de los algoritmos y conclusiones en vivo (CU-15)."""

from panel.comun.mqtt import Conexion
from panel.comun.seccion import Papel, Seccion
from panel.config import Config
from panel.laboratorio.datos import SUSCRIPCIONES, interpretar
from panel.laboratorio.logica import Vivo
from panel.laboratorio.rutas import crear_rutas


def crear(config: Config) -> Seccion:
    if config.mqtt is None:
        raise ValueError("Falta la configuración del broker")
    vivo = Vivo()
    conexion = Conexion(
        config.mqtt,
        "laboratorio",
        SUSCRIPCIONES,
        lambda tema, valor, _retenido: vivo.recibir(interpretar(tema, valor)),
    )
    return Seccion(
        "laboratorio",
        crear_rutas(vivo, lambda: conexion.conectada),
        Papel.ADMINISTRADOR,
        arrancar=conexion.arrancar,
        parar=conexion.parar,
    )
