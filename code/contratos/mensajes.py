"""Contenido de los mensajes internos `lab/v1/` (design.md, sección 4.3).

Los campos desconocidos se ignoran, para poder añadir campos opcionales sin
cambiar de versión. Los instantes son milisegundos en UTC.
"""

from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Instante = Annotated[int, Field(ge=0, strict=True)]
Puntuacion = Annotated[float, Field(ge=0, le=1, strict=True)]
Booleano = Annotated[bool, Field(strict=True)]


class Mensaje(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class EstadoSensor(Mensaje):
    """Último estado conocido. En `calibrando` y `movimiento`, None es «desconocido»."""

    conectado: Booleano
    calibrando: Booleano | None
    movimiento: Booleano | None
    instante: Instante


class LecturaSensor(Mensaje):
    secuencia: Annotated[int, Field(ge=0, strict=True)]
    instante: Instante
    puntuacion: Puntuacion | None
    umbral: Puntuacion | None
    movimiento: Booleano | None


class TipoEvento(StrEnum):
    INICIO = "inicio"
    FIN = "fin"


class EventoMovimiento(Mensaje):
    evento_id: UUID
    tipo: TipoEvento
    instante: Instante
    puntuacion_media: Puntuacion | None = None
    puntuacion_max: Puntuacion | None = None


class EstadoModulo(StrEnum):
    FUNCIONA = "funciona"
    CAIDO = "caido"


class SaludModulo(Mensaje):
    """`caido` es el testamento MQTT: su instante es el de la conexión, no el de la caída."""

    estado: EstadoModulo
    version: Annotated[str, Field(min_length=1)]
    instante: Instante
