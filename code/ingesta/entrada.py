"""Interpreta los mensajes de las placas. Es el único sitio que conoce su formato (RES-15)."""

import re

from pydantic import TypeAdapter, ValidationError

from contratos import temas
from ingesta.logica import Campo, Dato

_sensor_id = TypeAdapter(temas.SensorId)
_NUMERO = re.compile(r"\d(\.\d{1,10})?", re.ASCII)
_MAX_BYTES = 32

_CAMPOS = {
    temas.STATUS: (Campo.CONEXION, {"online": True, "offline": False}),
    temas.CALIBRATING: (Campo.CALIBRANDO, {"ON": True, "OFF": False}),
    temas.MOTION: (Campo.MOVIMIENTO, {"ON": True, "OFF": False}),
    temas.THRESHOLD: (Campo.UMBRAL, None),
    temas.MOVEMENT: (Campo.PUNTUACION, None),
}
SUSCRIPCIONES = [f"{temas.SENSORES}/+/{sufijo}" for sufijo in _CAMPOS]


class MensajeInvalido(ValueError):
    pass


def interpretar(tema: str, valor: bytes) -> Dato:
    prefijo = f"{temas.SENSORES}/"
    sensor_id, _, sufijo = tema.removeprefix(prefijo).partition("/")
    if not tema.startswith(prefijo) or sufijo not in _CAMPOS:
        raise MensajeInvalido("tema desconocido")
    try:
        _sensor_id.validate_python(sensor_id)
    except ValidationError:
        raise MensajeInvalido("identificador de sensor incorrecto") from None
    if len(valor) > _MAX_BYTES:
        raise MensajeInvalido("valor demasiado largo")
    try:
        texto = valor.decode("ascii")
    except UnicodeDecodeError:
        raise MensajeInvalido("valor que no es texto") from None

    campo, opciones = _CAMPOS[sufijo]
    if opciones is not None:
        if texto not in opciones:
            raise MensajeInvalido("valor desconocido")
        return Dato(sensor_id, campo, opciones[texto])
    # `float` admitiría «nan», «1_0» o espacios.
    if not _NUMERO.fullmatch(texto) or not 0 <= float(texto) <= 1:
        raise MensajeInvalido("número fuera de 0 a 1")
    return Dato(sensor_id, campo, float(texto))
