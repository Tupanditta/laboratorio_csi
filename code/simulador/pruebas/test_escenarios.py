from itertools import takewhile

import pytest

from contratos import temas
from simulador.config import ErrorDeConfiguracion, leer
from simulador.escenarios import CALIBRACION_MS, ESCENARIOS, INVALIDOS, Tipo, generar

MINUTOS = 10


def acciones(escenario, sensor="sim-1", semilla=1):
    return list(takewhile(lambda a: a.ms <= MINUTOS * 60_000, generar(escenario, sensor, semilla)))


def valores(lista, sufijo):
    return [a.valor for a in lista if a.tema.endswith(sufijo) and a.retenido]


@pytest.mark.parametrize("escenario", ESCENARIOS)
def test_misma_semilla_mismos_mensajes(escenario):
    assert acciones(escenario) == acciones(escenario)


def test_cambia_con_la_semilla_y_el_sensor():
    puntuaciones = {
        tuple(valores(acciones("movimiento", sensor, semilla), temas.MOVEMENT))
        for sensor, semilla in [("sim-1", 1), ("sim-2", 1), ("sim-1", 2)]
    }
    assert len(puntuaciones) == 3


@pytest.mark.parametrize("escenario", ESCENARIOS)
def test_orden_y_conexion_coherentes(escenario):
    """El tiempo no retrocede y solo se publica con la placa conectada."""
    conectada, anterior = False, 0
    for accion in acciones(escenario):
        assert accion.ms >= anterior
        anterior = accion.ms
        assert conectada is (accion.tipo is not Tipo.CONECTAR)
        if accion.tipo is not Tipo.PUBLICAR:
            conectada = accion.tipo is Tipo.CONECTAR


@pytest.mark.parametrize("escenario", ESCENARIOS)
def test_mensajes_retenidos_validos(escenario):
    lista = acciones(escenario)
    puntuaciones = [float(v) for v in valores(lista, temas.MOVEMENT)]
    assert puntuaciones and all(0 <= p <= 1 for p in puntuaciones)
    assert set(valores(lista, temas.MOTION)) <= {b"ON", b"OFF"}
    assert set(valores(lista, temas.CALIBRATING)) == {b"ON", b"OFF"}


def test_movimiento_alterna_inicio_y_fin():
    cambios = valores(acciones("movimiento"), temas.MOTION)
    assert len(cambios) > 10
    assert all(a != b for a, b in zip(cambios, cambios[1:], strict=False))


def test_tranquila_no_tiene_movimiento():
    assert valores(acciones("tranquila"), temas.MOTION) == [b"OFF"]


@pytest.mark.parametrize("escenario", ESCENARIOS)
def test_no_hay_datos_de_movimiento_mientras_calibra(escenario):
    calibrando = None
    for accion in acciones(escenario):
        if accion.tema.endswith(temas.CALIBRATING) and accion.retenido:
            if accion.valor == b"ON":
                calibrando = accion.ms
            else:
                assert accion.ms - calibrando == CALIBRACION_MS
                calibrando = None
        elif accion.tema.endswith((temas.MOTION, temas.MOVEMENT)):
            assert calibrando is None


@pytest.mark.parametrize(
    ("escenario", "tipo"),
    [("desconexion", Tipo.ENMUDECER), ("retenidos", Tipo.DESPEDIRSE)],
)
def test_se_apaga_en_mitad_de_un_movimiento_y_vuelve(escenario, tipo):
    lista = acciones(escenario)
    apagados = [i for i, a in enumerate(lista) if a.tipo is tipo]
    assert apagados
    for i in apagados:
        assert valores(lista[:i], temas.MOTION)[-1] == b"ON"
        assert i + 1 == len(lista) or lista[i + 1].tipo is Tipo.CONECTAR


def test_calibracion_interrumpe_un_movimiento():
    lista = acciones("calibracion")
    inicios = [
        i for i, a in enumerate(lista) if a.tema.endswith(temas.CALIBRATING) and a.valor == b"ON"
    ]
    assert len(inicios) > 2
    assert all(valores(lista[:i], temas.MOTION)[-1] == b"ON" for i in inicios[1:])


def test_invalidos_no_alteran_los_validos():
    lista = acciones("invalidos")
    assert [a for a in lista if a.retenido] == acciones("movimiento")
    enviados = {a.valor for a in lista if not a.retenido}
    assert enviados == {valor for _, valor in INVALIDOS}


def test_solo_admite_identificadores_simulados():
    with pytest.raises(ValueError, match="sim-"):
        generar("movimiento", "c6-1", 1)


ENTORNO = {
    "LAB_MQTT_HOST": "127.0.0.1",
    "LAB_MQTT_PUERTO": "1884",
    "LAB_MQTT_CLAVE_SIMULADOR": "clave-falsa-123",
}


def test_configuracion():
    config = leer(ENTORNO)
    assert (config.host, config.puerto) == ("127.0.0.1", 1884)
    assert "clave-falsa-123" not in repr(config)


@pytest.mark.parametrize("falta", ENTORNO)
def test_configuracion_incompleta_dice_que_falta(falta):
    with pytest.raises(ErrorDeConfiguracion, match=falta):
        leer({k: v for k, v in ENTORNO.items() if k != falta})


@pytest.mark.parametrize("puerto", ["0", "65536", "x", "-1"])
def test_puerto_invalido(puerto):
    with pytest.raises(ErrorDeConfiguracion, match="PUERTO"):
        leer({**ENTORNO, "LAB_MQTT_PUERTO": puerto})
