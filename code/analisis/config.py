"""Configuración del análisis. Lee solo sus variables de entorno."""

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from analisis.algoritmo import Algoritmo
from analisis.movimiento import Movimiento, Parametros

USUARIO = "analisis"


class ErrorDeConfiguracion(Exception):
    pass


Fabrica = Callable[[], Algoritmo]  # Crea el algoritmo para un sensor


@dataclass(frozen=True)
class Config:
    host: str
    puerto: int
    clave: str = field(repr=False)
    algoritmos: Mapping[str, Fabrica]
    usuario: str = USUARIO


def leer_umbral(texto: str) -> float:
    try:
        umbral = float(texto)
    except ValueError:
        umbral = 0
    if not 0 < umbral < 10:  # También descarta «nan».
        raise ErrorDeConfiguracion("El umbral de movimiento debe ser un número entre 0 y 10")
    return umbral


def _movimiento(entorno: Mapping[str, str]) -> Fabrica:
    texto = entorno.get("LAB_MOVIMIENTO_UMBRAL")
    parametros = Parametros(umbral=leer_umbral(texto)) if texto else Parametros()
    return lambda: Movimiento(parametros)


# Para añadir un algoritmo basta con su carpeta y una línea aquí.
DISPONIBLES: Mapping[str, Callable[[Mapping[str, str]], Fabrica]] = {"movimiento": _movimiento}


def leer(entorno: Mapping[str, str] = os.environ) -> Config:
    nombres = ("LAB_MQTT_HOST", "LAB_MQTT_PUERTO", "LAB_MQTT_CLAVE_ANALISIS")
    faltan = [nombre for nombre in nombres if not entorno.get(nombre)]
    if faltan:
        raise ErrorDeConfiguracion(f"Faltan variables de entorno: {', '.join(faltan)}")
    puerto = entorno["LAB_MQTT_PUERTO"]
    if not (puerto.isascii() and puerto.isdecimal()) or not 1 <= int(puerto) <= 65535:
        raise ErrorDeConfiguracion("LAB_MQTT_PUERTO no es un puerto válido")
    texto = entorno.get("LAB_ANALISIS_ALGORITMOS") or ",".join(DISPONIBLES)
    activos = [nombre.strip() for nombre in texto.split(",")]
    if desconocidos := [nombre for nombre in activos if nombre not in DISPONIBLES]:
        raise ErrorDeConfiguracion(
            f"LAB_ANALISIS_ALGORITMOS: no existe «{desconocidos[0]}». "
            f"Disponibles: {', '.join(DISPONIBLES)}"
        )
    return Config(
        host=entorno["LAB_MQTT_HOST"],
        puerto=int(puerto),
        clave=entorno["LAB_MQTT_CLAVE_ANALISIS"],
        algoritmos={nombre: DISPONIBLES[nombre](entorno) for nombre in activos},
    )


def leer_base(entorno: Mapping[str, str] = os.environ) -> Path:
    if not entorno.get("LAB_DIR_DATOS"):
        raise ErrorDeConfiguracion("Falta la variable de entorno LAB_DIR_DATOS")
    return Path(entorno["LAB_DIR_DATOS"]) / "captura.db"
