"""Configuración del panel. Lee solo sus variables de entorno."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

PUERTO = 8000


class ErrorDeConfiguracion(Exception):
    pass


@dataclass(frozen=True)
class Config:
    datos: Path
    puerto: int = PUERTO
    origen: str = f"http://127.0.0.1:{PUERTO}"


def leer_datos(entorno: Mapping[str, str] = os.environ) -> Path:
    if not entorno.get("LAB_DIR_DATOS"):
        raise ErrorDeConfiguracion("Falta la variable de entorno LAB_DIR_DATOS")
    return Path(entorno["LAB_DIR_DATOS"])


def leer(entorno: Mapping[str, str] = os.environ) -> Config:
    puerto = entorno.get("LAB_PANEL_PUERTO") or str(PUERTO)
    if not (puerto.isascii() and puerto.isdecimal()) or not 1 <= int(puerto) <= 65535:
        raise ErrorDeConfiguracion("LAB_PANEL_PUERTO no es un puerto válido")
    origen = entorno.get("LAB_PANEL_ORIGEN") or f"http://127.0.0.1:{puerto}"
    partes = urlsplit(origen)
    if partes.scheme not in ("http", "https") or f"{partes.scheme}://{partes.netloc}" != origen:
        raise ErrorDeConfiguracion("LAB_PANEL_ORIGEN debe ser como https://nombre, sin nada detrás")
    # Sin cifrar solo se admite para desarrollar en el propio ordenador (RNF-24).
    if partes.scheme == "http" and partes.hostname not in ("127.0.0.1", "localhost"):
        raise ErrorDeConfiguracion("LAB_PANEL_ORIGEN debe usar https")
    return Config(leer_datos(entorno), int(puerto), origen)
