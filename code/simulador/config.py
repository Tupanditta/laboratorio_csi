"""Configuración del simulador. Lee solo sus variables de entorno."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

USUARIO = "simulador"


class ErrorDeConfiguracion(Exception):
    pass


@dataclass(frozen=True)
class Config:
    host: str
    puerto: int
    clave: str = field(repr=False)
    usuario: str = USUARIO
    keepalive_s: int = 15  # El de ESPHome por defecto.


def leer(entorno: Mapping[str, str] = os.environ) -> Config:
    nombres = ("LAB_MQTT_HOST", "LAB_MQTT_PUERTO", "LAB_MQTT_CLAVE_SIMULADOR")
    faltan = [nombre for nombre in nombres if not entorno.get(nombre)]
    if faltan:
        raise ErrorDeConfiguracion(f"Faltan variables de entorno: {', '.join(faltan)}")
    host, puerto, clave = (entorno[nombre] for nombre in nombres)
    if not puerto.isdecimal() or not 1 <= int(puerto) <= 65535:
        raise ErrorDeConfiguracion("LAB_MQTT_PUERTO no es un puerto válido")
    return Config(host, int(puerto), clave)
