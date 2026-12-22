import pytest
from pydantic import ValidationError

from contratos import temas
from contratos.mensajes import (
    ConfigAlgoritmo,
    EstadoCaptura,
    EstadoSensor,
    EventoMovimiento,
    IniciarSesion,
    LecturaSensor,
    SaludModulo,
    TrazaAlgoritmo,
    orden_captura,
)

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


PASOS = [{"nombre": "variacion", "valor": [0.1, None]}, {"nombre": "resumen", "valor": 0.1}]
TRAZA = {"version": "1", "instante": 1, "pasos": PASOS, "conclusion": "movimiento"}


def test_traza_y_configuracion_de_un_algoritmo():
    traza = TrazaAlgoritmo.model_validate(TRAZA)
    assert TrazaAlgoritmo.model_validate_json(traza.model_dump_json()) == traza
    config = {"version": "1", "parametros": {"umbral": 0.5, "filtro": True}, "pasos": []}
    assert ConfigAlgoritmo.model_validate(config).parametros == config["parametros"]
    for malo in ("NaN", "Infinity"):  # SQLite no los admite como JSON.
        with pytest.raises(ValidationError):
            TrazaAlgoritmo.model_validate_json(traza.model_dump_json().replace("0.1", malo))


SENSOR = {"sensor_id": "c6-1", "habitacion": None, "antena": "externa", "modo": "router"}
INICIAR = {
    "accion": "iniciar", "orden_id": UUID, "nombre": "Prueba",
    "etiquetas": [{"nombre": "vacía", "tipo": "situacion"}], "sensores": [SENSOR],
}  # fmt: skip


def test_ordenes_de_captura():
    orden = orden_captura.validate_python(INICIAR)
    assert isinstance(orden, IniciarSesion)
    assert orden_captura.validate_json(orden.model_dump_json()) == orden
    assert EstadoCaptura.model_validate_json(EstadoCaptura().model_dump_json()).sesion_id is None


@pytest.mark.parametrize(
    "cambio",
    [
        {"accion": "otra"},
        {"accion": "detener"},  # Le falta la sesión.
        {"sensores": []},
        {"sensores": [SENSOR | {"distancia_m": 0}]},
        {"sensores": [SENSOR | {"sensor_id": "a/b"}]},
        {"nombre": "a" * 81},
    ],
)
def test_ordenes_invalidas(cambio):
    with pytest.raises(ValidationError):
        orden_captura.validate_python(INICIAR | cambio)


def test_temas():
    assert temas.csi_sensor("c6-3") == "lab/v1/sensor/c6-3/csi"
    assert temas.config_algoritmo("espectre", "c6-1") == "lab/v1/algoritmo/espectre/config/c6-1"
    assert temas.traza_algoritmo("espectre", "c6-1") == "lab/v1/algoritmo/espectre/traza/c6-1"
    assert temas.de_placa("sim-1", temas.MOTION) == "lab/sensores/sim-1/binary_sensor/motion/state"
    assert temas.estado_sensor("c6-1") == "lab/v1/sensor/c6-1/estado"
    assert temas.lectura_sensor("c6-1") == "lab/v1/sensor/c6-1/lectura"
    assert temas.evento_sensor("c6-1") == "lab/v1/sensor/c6-1/evento"
    assert temas.salud("ingesta") == "lab/v1/salud/ingesta"


@pytest.mark.parametrize("malo", ["", "+", "#", "a/b", "C6", "-a", "a" * 33, "a\n"])
def test_identificador_de_sensor_invalido(malo):
    with pytest.raises(ValidationError):
        temas.estado_sensor(malo)
