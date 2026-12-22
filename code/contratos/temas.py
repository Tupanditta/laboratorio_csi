"""Nombres de los temas MQTT (base_datos.md, sección 3, y design.md, sección 4)."""

from typing import Annotated

from pydantic import StringConstraints, TypeAdapter

# Sin mayúsculas, barras ni comodines de MQTT, para que un identificador
# nunca pueda salirse de su tema.
SensorId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,31}\z", strict=True)]
_sensor_id = TypeAdapter(SensorId)

# --- Placas (formato de ESPHome y ESPectre, por verificar con la placa) ---
SENSORES = "lab/sensores"
STATUS = "status"
MOTION = "binary_sensor/motion/state"
CALIBRATING = "binary_sensor/calibrating/state"
MOVEMENT = "sensor/movement/state"
THRESHOLD = "number/threshold/state"
CSI_BRUTO = "csi/bruto"  # Solo la placa de laboratorio (design.md, sección 4.2)

# --- Mensajes internos ---
INTERNO = "lab/v1"


def de_placa(sensor_id: str, sufijo: str) -> str:
    return f"{SENSORES}/{_sensor_id.validate_python(sensor_id)}/{sufijo}"


def estado_sensor(sensor_id: str) -> str:
    return f"{INTERNO}/sensor/{_sensor_id.validate_python(sensor_id)}/estado"


def lectura_sensor(sensor_id: str) -> str:
    return f"{INTERNO}/sensor/{_sensor_id.validate_python(sensor_id)}/lectura"


def evento_sensor(sensor_id: str) -> str:
    return f"{INTERNO}/sensor/{_sensor_id.validate_python(sensor_id)}/evento"


def salud(modulo: str) -> str:
    return f"{INTERNO}/salud/{modulo}"
