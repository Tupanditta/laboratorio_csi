import pytest

from contratos import temas
from contratos.mensajes import EstadoModulo
from ingesta import salida
from ingesta.config import ErrorDeConfiguracion, leer
from ingesta.entrada import MensajeInvalido, interpretar
from ingesta.logica import (
    Campo,
    Dato,
    EstadoCambiado,
    EventoAbierto,
    EventoActualizado,
    EventoCerrado,
    Lectura,
    Motivo,
    UmbralCambiado,
)

ID = "6f0d6c1e-3b0a-4a57-9d6e-1f2a3b4c5d6e"


@pytest.mark.parametrize(
    ("sufijo", "valor", "campo", "esperado"),
    [
        (temas.STATUS, b"online", Campo.CONEXION, True),
        (temas.STATUS, b"offline", Campo.CONEXION, False),
        (temas.MOTION, b"ON", Campo.MOVIMIENTO, True),
        (temas.CALIBRATING, b"OFF", Campo.CALIBRANDO, False),
        (temas.THRESHOLD, b"0.50", Campo.UMBRAL, 0.5),
        (temas.MOVEMENT, b"0", Campo.PUNTUACION, 0.0),
        (temas.MOVEMENT, b"1.000", Campo.PUNTUACION, 1.0),
    ],
)
def test_interpreta(sufijo, valor, campo, esperado):
    assert interpretar(temas.de_placa("c6-1", sufijo), valor) == Dato("c6-1", campo, esperado)


@pytest.mark.parametrize(
    "valor",
    [b"", b"nan", b"inf", b"1.7", b"-0.2", b"1e-1", b"0_1", b" 0.5", b"0.5\n", b"abc", b"\xff",
     b"9" * 5000, b"0." + b"1" * 40, "٠".encode()],
)  # fmt: skip
def test_rechaza_numeros_invalidos(valor):
    with pytest.raises(MensajeInvalido):
        interpretar(temas.de_placa("c6-1", temas.MOVEMENT), valor)


@pytest.mark.parametrize(
    ("tema", "valor"),
    [
        ("lab/sensores/c6-1/binary_sensor/motion/state", b"on"),
        ("lab/sensores/c6-1/status", b"dormido"),
        ("lab/sensores/C6 1/status", b"online"),
        ("lab/sensores/c6-1/otro", b"1"),
        ("lab/sensores/status", b"online"),
        ("otro/c6-1/status", b"online"),
    ],
)
def test_rechaza_temas_y_opciones_desconocidos(tema, valor):
    with pytest.raises(MensajeInvalido):
        interpretar(tema, valor)


def test_publicaciones():
    estado = salida.publicacion(EstadoCambiado("s", True, False, None, 0.1, 5))
    assert (estado.tema, estado.qos, estado.retenido) == ("lab/v1/sensor/s/estado", 1, True)
    lectura = salida.publicacion(Lectura("s", 0, 5, 0.1, None, False))
    assert (lectura.tema, lectura.qos, lectura.retenido) == ("lab/v1/sensor/s/lectura", 0, False)
    inicio = salida.publicacion(EventoAbierto(ID, "s", 5, False))
    fin = salida.publicacion(EventoCerrado(ID, "s", 9, Motivo.NORMAL, 0.5, 0.6))
    assert inicio.tema == fin.tema == "lab/v1/sensor/s/evento"
    assert (inicio.mensaje.tipo, fin.mensaje.tipo) == ("inicio", "fin")
    assert (fin.mensaje.instante, fin.mensaje.puntuacion_max) == (9, 0.6)
    assert salida.salud(EstadoModulo.CAIDO, 5).retenido
    config = salida.publicacion(UmbralCambiado("s", 0.5))
    assert (config.tema, config.retenido) == ("lab/v1/algoritmo/espectre/config/s", True)
    assert config.mensaje.parametros == {"umbral": 0.5}


def test_lo_que_solo_se_guarda_no_se_publica():
    assert salida.publicacion(EventoActualizado(ID, 0.1, 0.1)) is None
    assert salida.publicacion(EstadoCambiado("s", True, None, None, 0.1, 5, False)) is None


ENTORNO = {
    "LAB_MQTT_HOST": "127.0.0.1",
    "LAB_MQTT_PUERTO": "1884",
    "LAB_MQTT_CLAVE_INGESTA": "clave-falsa-123",
    "LAB_DIR_DATOS": "/datos",
}


def test_configuracion():
    config = leer(ENTORNO)
    assert (str(config.base), config.conservacion_dias) == ("/datos/eventos.db", 365)
    assert "clave-falsa-123" not in repr(config)


@pytest.mark.parametrize("falta", ENTORNO)
def test_configuracion_incompleta(falta):
    with pytest.raises(ErrorDeConfiguracion, match=falta):
        leer({k: v for k, v in ENTORNO.items() if k != falta})


@pytest.mark.parametrize("dias", ["0", "-1", "x", "²"])
def test_conservacion_invalida(dias):
    with pytest.raises(ErrorDeConfiguracion, match="CONSERVACION"):
        leer({**ENTORNO, "LAB_CONSERVACION_DIAS": dias})
