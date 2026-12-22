"""Mensajes internos que alimentan el laboratorio (design.md, sección 4.3)."""

from dataclasses import dataclass

from contratos import temas
from contratos.csi import Lote, decodificar
from contratos.mensajes import ConfigAlgoritmo, EstadoSensor, LecturaSensor, TrazaAlgoritmo

SUSCRIPCIONES = [
    (f"{temas.INTERNO}/sensor/+/estado", 1),
    (f"{temas.INTERNO}/sensor/+/lectura", 0),
    (f"{temas.INTERNO}/sensor/+/csi", 0),
    (f"{temas.INTERNO}/algoritmo/+/config/+", 1),
    (f"{temas.INTERNO}/algoritmo/+/traza/+", 0),
]


@dataclass(frozen=True)
class Mensaje:
    sensor_id: str
    contenido: EstadoSensor | LecturaSensor | Lote | ConfigAlgoritmo | TrazaAlgoritmo | None
    algoritmo: str | None = None


def interpretar(tema: str, valor: bytes) -> Mensaje:
    """Lanza ValueError si no se entiende."""
    match tema.split("/"):
        case [_, _, "sensor", sensor, "estado"]:
            return Mensaje(sensor, EstadoSensor.model_validate_json(valor))
        case [_, _, "sensor", sensor, "lectura"]:
            return Mensaje(sensor, LecturaSensor.model_validate_json(valor))
        case [_, _, "sensor", sensor, "csi"]:
            return Mensaje(sensor, decodificar(valor))
        case [_, _, "algoritmo", algoritmo, "config", sensor]:
            # Vacío: el algoritmo ya no está activo.
            config = ConfigAlgoritmo.model_validate_json(valor) if valor else None
            return Mensaje(sensor, config, algoritmo)
        case [_, _, "algoritmo", algoritmo, "traza", sensor]:
            return Mensaje(sensor, TrazaAlgoritmo.model_validate_json(valor), algoritmo)
    raise ValueError("tema desconocido")
