"""Configuración de la captura. Lee solo sus variables de entorno."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

USUARIO = "captura"


class ErrorDeConfiguracion(Exception):
    pass


@dataclass(frozen=True)
class Config:
    host: str
    puerto: int
    clave: str = field(repr=False)
    base: Path
    usuario: str = USUARIO


def leer(entorno: Mapping[str, str] = os.environ) -> Config:
    nombres = ("LAB_MQTT_HOST", "LAB_MQTT_PUERTO", "LAB_MQTT_CLAVE_CAPTURA", "LAB_DIR_DATOS")
    faltan = [nombre for nombre in nombres if not entorno.get(nombre)]
    if faltan:
        raise ErrorDeConfiguracion(f"Faltan variables de entorno: {', '.join(faltan)}")
    puerto = entorno["LAB_MQTT_PUERTO"]
    if not (puerto.isascii() and puerto.isdecimal()) or not 1 <= int(puerto) <= 65535:
        raise ErrorDeConfiguracion("LAB_MQTT_PUERTO no es un puerto válido")
    return Config(
        host=entorno["LAB_MQTT_HOST"],
        puerto=int(puerto),
        clave=entorno["LAB_MQTT_CLAVE_CAPTURA"],
        base=Path(entorno["LAB_DIR_DATOS"]) / "captura.db",
    )
