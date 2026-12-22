"""Configuración de la ingesta. Lee solo sus variables de entorno."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

USUARIO = "ingesta"
CONSERVACION_DIAS = 365


class ErrorDeConfiguracion(Exception):
    pass


@dataclass(frozen=True)
class Config:
    host: str
    puerto: int
    clave: str = field(repr=False)
    base: Path
    conservacion_dias: int = CONSERVACION_DIAS
    usuario: str = USUARIO


def _entero(nombre: str, texto: str, maximo: int) -> int:
    if not (texto.isascii() and texto.isdecimal()) or not 1 <= int(texto) <= maximo:
        raise ErrorDeConfiguracion(f"{nombre} debe ser un número entre 1 y {maximo}")
    return int(texto)


def leer(entorno: Mapping[str, str] = os.environ) -> Config:
    nombres = ("LAB_MQTT_HOST", "LAB_MQTT_PUERTO", "LAB_MQTT_CLAVE_INGESTA", "LAB_DIR_DATOS")
    faltan = [nombre for nombre in nombres if not entorno.get(nombre)]
    if faltan:
        raise ErrorDeConfiguracion(f"Faltan variables de entorno: {', '.join(faltan)}")
    dias = entorno.get("LAB_CONSERVACION_DIAS") or str(CONSERVACION_DIAS)
    return Config(
        host=entorno["LAB_MQTT_HOST"],
        puerto=_entero("LAB_MQTT_PUERTO", entorno["LAB_MQTT_PUERTO"], 65535),
        clave=entorno["LAB_MQTT_CLAVE_INGESTA"],
        base=Path(entorno["LAB_DIR_DATOS"]) / "eventos.db",
        conservacion_dias=_entero("LAB_CONSERVACION_DIAS", dias, 36500),
    )
