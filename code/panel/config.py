"""Configuración del panel. Lee solo sus variables de entorno."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

PUERTO = 8000


class ErrorDeConfiguracion(Exception):
    pass


@dataclass(frozen=True)
class Mqtt:
    host: str
    puerto: int
    clave: str = field(repr=False)
    usuario: str = "panel"


@dataclass(frozen=True)
class Config:
    datos: Path
    puerto: int = PUERTO
    origen: str = f"http://127.0.0.1:{PUERTO}"
    mqtt: Mqtt | None = None  # Sin él, las secciones en directo no están disponibles.


def leer_datos(entorno: Mapping[str, str] = os.environ) -> Path:
    if not entorno.get("LAB_DIR_DATOS"):
        raise ErrorDeConfiguracion("Falta la variable de entorno LAB_DIR_DATOS")
    return Path(entorno["LAB_DIR_DATOS"])


def _puerto(nombre: str, texto: str) -> int:
    if not (texto.isascii() and texto.isdecimal()) or not 1 <= int(texto) <= 65535:
        raise ErrorDeConfiguracion(f"{nombre} no es un puerto válido")
    return int(texto)


def _leer_mqtt(entorno: Mapping[str, str]) -> Mqtt:
    nombres = ("LAB_MQTT_HOST", "LAB_MQTT_PUERTO", "LAB_MQTT_CLAVE_PANEL")
    if faltan := [nombre for nombre in nombres if not entorno.get(nombre)]:
        raise ErrorDeConfiguracion(f"Faltan variables de entorno: {', '.join(faltan)}")
    host, puerto, clave = (entorno[nombre] for nombre in nombres)
    return Mqtt(host, _puerto("LAB_MQTT_PUERTO", puerto), clave)


def leer(entorno: Mapping[str, str] = os.environ) -> Config:
    puerto = _puerto("LAB_PANEL_PUERTO", entorno.get("LAB_PANEL_PUERTO") or str(PUERTO))
    origen = entorno.get("LAB_PANEL_ORIGEN") or f"http://127.0.0.1:{puerto}"
    partes = urlsplit(origen)
    if partes.scheme not in ("http", "https") or f"{partes.scheme}://{partes.netloc}" != origen:
        raise ErrorDeConfiguracion("LAB_PANEL_ORIGEN debe ser como https://nombre, sin nada detrás")
    # Sin cifrar solo se admite para desarrollar en el propio ordenador (RNF-24).
    if partes.scheme == "http" and partes.hostname not in ("127.0.0.1", "localhost"):
        raise ErrorDeConfiguracion("LAB_PANEL_ORIGEN debe usar https")
    return Config(leer_datos(entorno), puerto, origen, _leer_mqtt(entorno))
