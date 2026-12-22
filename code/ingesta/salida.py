"""Convierte los cambios en mensajes internos (design.md, sección 4.3)."""

from typing import NamedTuple

from contratos import temas
from contratos.mensajes import (
    ConfigAlgoritmo,
    EstadoModulo,
    EstadoSensor,
    EventoMovimiento,
    LecturaSensor,
    Mensaje,
    SaludModulo,
    TipoEvento,
)
from ingesta import VERSION
from ingesta.logica import (
    Cambio,
    EstadoCambiado,
    EventoAbierto,
    EventoCerrado,
    Lectura,
    UmbralCambiado,
)


class Publicacion(NamedTuple):
    tema: str
    mensaje: Mensaje
    qos: int
    retenido: bool


def publicacion(cambio: Cambio) -> Publicacion | None:
    match cambio:
        case EstadoCambiado(publicar=True):
            estado = EstadoSensor(
                conectado=cambio.conectado,
                calibrando=cambio.calibrando,
                movimiento=cambio.movimiento,
                instante=cambio.instante,
            )
            return Publicacion(temas.estado_sensor(cambio.sensor_id), estado, 1, True)
        case Lectura():
            lectura = LecturaSensor(
                secuencia=cambio.secuencia,
                instante=cambio.instante,
                puntuacion=cambio.puntuacion,
                umbral=cambio.umbral,
                movimiento=cambio.movimiento,
            )
            return Publicacion(temas.lectura_sensor(cambio.sensor_id), lectura, 0, False)
        case EventoAbierto():
            evento = EventoMovimiento(
                evento_id=cambio.evento_id, tipo=TipoEvento.INICIO, instante=cambio.inicio
            )
            return Publicacion(temas.evento_sensor(cambio.sensor_id), evento, 1, False)
        case EventoCerrado():
            evento = EventoMovimiento(
                evento_id=cambio.evento_id,
                tipo=TipoEvento.FIN,
                instante=cambio.fin,
                puntuacion_media=cambio.media,
                puntuacion_max=cambio.maxima,
            )
            return Publicacion(temas.evento_sensor(cambio.sensor_id), evento, 1, False)
        case UmbralCambiado():
            # ESPectre no dice su versión y calcula dentro de la placa: no hay pasos que
            # explicar (RES-28).
            config = ConfigAlgoritmo(
                version="desconocida", parametros={"umbral": cambio.umbral}, pasos=()
            )
            return Publicacion(
                temas.config_algoritmo("espectre", cambio.sensor_id), config, 1, True
            )
    return None


def salud(estado: EstadoModulo, instante: int) -> Publicacion:
    mensaje = SaludModulo(estado=estado, version=VERSION, instante=instante)
    return Publicacion(temas.salud("ingesta"), mensaje, 1, True)
