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
CAPTURA_ORDEN = f"{INTERNO}/captura/orden"
CAPTURA_RESPUESTA = f"{INTERNO}/captura/respuesta"
CAPTURA_ESTADO = f"{INTERNO}/captura/estado"


def de_placa(sensor_id: str, sufijo: str) -> str:
    return f"{SENSORES}/{_sensor_id.validate_python(sensor_id)}/{sufijo}"


def estado_sensor(sensor_id: str) -> str:
    return f"{INTERNO}/sensor/{_sensor_id.validate_python(sensor_id)}/estado"


def lectura_sensor(sensor_id: str) -> str:
    return f"{INTERNO}/sensor/{_sensor_id.validate_python(sensor_id)}/lectura"


def evento_sensor(sensor_id: str) -> str:
    return f"{INTERNO}/sensor/{_sensor_id.validate_python(sensor_id)}/evento"


def csi_sensor(sensor_id: str) -> str:
    return f"{INTERNO}/sensor/{_sensor_id.validate_python(sensor_id)}/csi"


def config_algoritmo(algoritmo: str, sensor_id: str) -> str:
    return _de_algoritmo(algoritmo, "config", sensor_id)


def traza_algoritmo(algoritmo: str, sensor_id: str) -> str:
    return _de_algoritmo(algoritmo, "traza", sensor_id)


def _de_algoritmo(algoritmo: str, tipo: str, sensor_id: str) -> str:
    nombre, sensor = _sensor_id.validate_python(algoritmo), _sensor_id.validate_python(sensor_id)
    return f"{INTERNO}/algoritmo/{nombre}/{tipo}/{sensor}"


def salud(modulo: str) -> str:
    return f"{INTERNO}/salud/{modulo}"
