"""Grabar, revisar y comparar sesiones (CU-08 y CU-09)."""

from panel.comun.casa import sensores_activos
from panel.comun.mqtt import Conexion
from panel.comun.seccion import Papel, Seccion
from panel.config import Config
from panel.sesiones.datos import Archivo
from panel.sesiones.logica import Sesiones
from panel.sesiones.ordenes import SUSCRIPCIONES, Grabadora
from panel.sesiones.rutas import crear_rutas


def crear(config: Config) -> Seccion:
    if config.mqtt is None:
        raise ValueError("Falta la configuración del broker")
    grabadora = Grabadora()
    conexion = Conexion(config.mqtt, "sesiones", SUSCRIPCIONES, grabadora.recibir)
    grabadora.conexion = conexion
    sesiones = Sesiones(
        Archivo(config.datos / "captura.db"),
        grabadora,
        lambda: sensores_activos(config.datos / "casa.db"),
    )
    return Seccion(
        "sesiones",
        crear_rutas(sesiones),
        Papel.ADMINISTRADOR,
        arrancar=conexion.arrancar,
        parar=conexion.parar,
    )
