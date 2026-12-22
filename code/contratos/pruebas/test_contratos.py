import pytest
from pydantic import ValidationError

from contratos import temas
from contratos.mensajes import EstadoSensor, EventoMovimiento, LecturaSensor, SaludModulo

UUID = "6f0d6c1e-3b0a-4a57-9d6e-1f2a3b4c5d6e"
VALIDOS = [
    (EstadoSensor, {"conectado": True, "calibrando": None, "movimiento": None, "instante": 1}),
    (
        LecturaSensor,
        {"secuencia": 0, "instante": 1, "puntuacion": 0.5, "umbral": 1, "movimiento": True},
    ),
    (EventoMovimiento, {"evento_id": UUID, "tipo": "inicio", "instante": 1}),
    (SaludModulo, {"estado": "funciona", "version": "0.2.0", "instante": 1}),
]


@pytest.mark.parametrize(("modelo", "datos"), VALIDOS)
def test_ida_y_vuelta_en_json(modelo, datos):
    mensaje = modelo.model_validate(datos)
    assert modelo.model_validate_json(mensaje.model_dump_json()) == mensaje


@pytest.mark.parametrize(("modelo", "datos"), VALIDOS)
def test_ignora_campos_desconocidos(modelo, datos):
    assert modelo.model_validate({**datos, "nuevo": 1}) == modelo.model_validate(datos)


@pytest.mark.parametrize(
    ("modelo", "cambio"),
    [
        (0, {"instante": -1}),
        (0, {"instante": "1"}),
        (0, {"conectado": None}),
        (0, {"movimiento": "ON"}),
        (1, {"puntuacion": 1.01}),
        (1, {"puntuacion": float("nan")}),
        (1, {"secuencia": -1}),
        (2, {"evento_id": "no-es-un-uuid"}),
        (2, {"tipo": "otro"}),
        (3, {"estado": "otro"}),
        (3, {"version": ""}),
    ],
)
def test_rechaza_valores_invalidos(modelo, cambio):
    clase, datos = VALIDOS[modelo]
    with pytest.raises(ValidationError):
        clase.model_validate({**datos, **cambio})


@pytest.mark.parametrize(("modelo", "datos"), VALIDOS)
def test_exige_el_instante(modelo, datos):
    with pytest.raises(ValidationError):
        modelo.model_validate({k: v for k, v in datos.items() if k != "instante"})


def test_temas():
    assert temas.de_placa("sim-1", temas.MOTION) == "lab/sensores/sim-1/binary_sensor/motion/state"
    assert temas.estado_sensor("c6-1") == "lab/v1/sensor/c6-1/estado"
    assert temas.lectura_sensor("c6-1") == "lab/v1/sensor/c6-1/lectura"
    assert temas.evento_sensor("c6-1") == "lab/v1/sensor/c6-1/evento"
    assert temas.salud("ingesta") == "lab/v1/salud/ingesta"


@pytest.mark.parametrize("malo", ["", "+", "#", "a/b", "C6", "-a", "a" * 33, "a\n"])
def test_identificador_de_sensor_invalido(malo):
    with pytest.raises(ValidationError):
        temas.estado_sensor(malo)
