"""Qué funciona y qué no: broker, módulos y sensores (CU-07)."""

from contratos import temas
from contratos.mensajes import EstadoModulo
from panel.comun.casa import sensores_activos
from panel.comun.mqtt import Conexion
from panel.comun.seccion import Papel, Seccion
from panel.config import Config
from panel.salud.datos import leer_vistos
from panel.salud.latido import Latido, mensaje
from panel.salud.logica import Salud
from panel.salud.rutas import crear_rutas


def crear(config: Config) -> Seccion:
    if config.mqtt is None:
        raise ValueError("Falta la configuración del broker")
    salud = Salud(
        lambda: sensores_activos(config.datos / "casa.db"),
        lambda: leer_vistos(config.datos / "eventos.db"),
    )
    conexion = Conexion(
        config.mqtt,
        "salud",
        [(f"{temas.INTERNO}/salud/+", 1)],
        salud.recibir,
        testamento=(temas.salud("panel"), mensaje(EstadoModulo.CAIDO)),
    )
    salud.conexion = conexion
    latido = Latido(conexion)

    def arrancar() -> None:
        conexion.arrancar()
        latido.arrancar()

    def parar() -> None:
        latido.parar()
        conexion.parar()

    return Seccion("salud", crear_rutas(salud), Papel.ADMINISTRADOR, arrancar, parar)
