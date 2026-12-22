"""Interpreta los mensajes que recibe. Es el único sitio que conoce el CSI de la placa (RES-15)."""

from dataclasses import dataclass

from pydantic import TypeAdapter, ValidationError

from contratos import temas
from contratos.csi import FORMATO, LoteInvalido, decodificar
from contratos.mensajes import (
    ConfigAlgoritmo,
    EstadoSensor,
    LecturaSensor,
    OrdenCaptura,
    TrazaAlgoritmo,
    orden_captura,
)

_identificador = TypeAdapter(temas.SensorId)
SUSCRIPCIONES = [
    f"{temas.SENSORES}/+/{temas.CSI_BRUTO}",
    f"{temas.INTERNO}/sensor/+/estado",
    f"{temas.INTERNO}/sensor/+/lectura",
    f"{temas.INTERNO}/algoritmo/+/config/+",
    f"{temas.INTERNO}/algoritmo/+/traza/+",
    temas.CAPTURA_ORDEN,
]


class MensajeInvalido(ValueError):
    pass


@dataclass(frozen=True)
class Csi:
    sensor_id: str
    secuencia: int
    num_paquetes: int
    formato: int
    datos: bytes  # Formato interno (contratos/csi.py)


@dataclass(frozen=True)
class Estado:
    sensor_id: str
    estado: EstadoSensor


@dataclass(frozen=True)
class Lectura:
    sensor_id: str
    lectura: LecturaSensor


@dataclass(frozen=True)
class Config:
    algoritmo: str
    sensor_id: str
    config: ConfigAlgoritmo | None  # None: el algoritmo ya no está activo


@dataclass(frozen=True)
class Traza:
    algoritmo: str
    sensor_id: str
    traza: TrazaAlgoritmo


Entrada = Csi | Estado | Lectura | Config | Traza | OrdenCaptura


def interpretar(tema: str, valor: bytes) -> Entrada:
    try:
        return _interpretar(tema.split("/"), valor)
    except ValidationError as error:
        raise MensajeInvalido(error.errors(include_input=False)[0]["msg"]) from None
    except LoteInvalido as error:
        raise MensajeInvalido(str(error)) from None


def _interpretar(partes: list[str], valor: bytes) -> Entrada:
    match partes:
        case ["lab", "sensores", sensor, "csi", "bruto"]:
            lote = decodificar(valor)
            # Hoy el formato interno es igual al de la placa. Cuando se conozca el real,
            # la conversión irá aquí y ningún otro módulo cambiará.
            return Csi(_id(sensor), lote.secuencia, len(lote.paquetes), FORMATO, valor)
        case ["lab", "v1", "sensor", sensor, "estado"]:
            return Estado(_id(sensor), EstadoSensor.model_validate_json(valor))
        case ["lab", "v1", "sensor", sensor, "lectura"]:
            return Lectura(_id(sensor), LecturaSensor.model_validate_json(valor))
        case ["lab", "v1", "algoritmo", algoritmo, "config", sensor]:
            config = ConfigAlgoritmo.model_validate_json(valor) if valor else None
            return Config(_id(algoritmo), _id(sensor), config)
        case ["lab", "v1", "algoritmo", algoritmo, "traza", sensor]:
            traza = TrazaAlgoritmo.model_validate_json(valor)
            return Traza(_id(algoritmo), _id(sensor), traza)
        case ["lab", "v1", "captura", "orden"]:
            return orden_captura.validate_json(valor)
    raise MensajeInvalido("tema desconocido")


def _id(texto: str) -> str:
    return _identificador.validate_python(texto)
