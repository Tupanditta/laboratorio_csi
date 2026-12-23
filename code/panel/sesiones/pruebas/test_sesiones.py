import json
import threading
import time
from uuid import uuid4

import pytest

from contratos import temas
from contratos.mensajes import DetenerSesion, EliminarSesion
from panel.comun.casa import SensorDeCasa
from panel.sesiones.logica import (
    DatoNoValido,
    SensorElegido,
    SesionDesconocida,
    Sesiones,
    diferencias,
)
from panel.sesiones.ordenes import GrabacionNoDisponible, Grabadora, OrdenRechazada

SALUD = {"estado": "funciona", "version": "1", "instante": 100_000}


class Broker:
    """Hace de `captura`: responde a cada orden con lo que se le indique."""

    def __init__(self, respuesta=None):
        self.conectada, self.respuesta, self.ordenes = True, respuesta, []
        self.grabadora = Grabadora(lambda: 101_000, espera_s=0.2)
        self.grabadora.conexion = self

    def llega(self, tema, datos):
        self.grabadora.recibir(tema, json.dumps(datos).encode(), False)

    def publicar(self, tema, valor):
        if not self.conectada:
            return False
        orden = json.loads(valor)
        self.ordenes.append(orden)
        self.llega(temas.CAPTURA_RESPUESTA, {"orden_id": str(uuid4()), "correcta": True})  # Ajena
        if self.respuesta is not None:
            datos = {"orden_id": orden["orden_id"]} | self.respuesta
            threading.Timer(0.02, self.llega, (temas.CAPTURA_RESPUESTA, datos)).start()
        return True


def detener():
    return DetenerSesion(orden_id=uuid4(), sesion_id=3)


# --- Órdenes ---


def test_orden_aceptada_y_rechazada():
    assert Broker({"correcta": True, "sesion_id": 3}).grabadora.ordenar(detener()).sesion_id == 3
    with pytest.raises(OrdenRechazada, match="no se graba"):
        Broker({"correcta": False, "error": "no se graba"}).grabadora.ordenar(detener())


def test_si_nadie_responde_no_se_espera_sin_fin():
    broker = Broker()
    inicio = time.monotonic()
    with pytest.raises(GrabacionNoDisponible):
        broker.grabadora.ordenar(detener())
    assert time.monotonic() - inicio < 1
    assert broker.grabadora._esperando == {}
    broker.conectada = False
    with pytest.raises(GrabacionNoDisponible):
        broker.grabadora.ordenar(detener())


@pytest.mark.parametrize(
    ("salud", "conectada", "disponible"),
    [
        (SALUD, True, True),
        (SALUD, False, False),
        (SALUD | {"estado": "caido"}, True, False),
        (SALUD | {"instante": 101_000 - 30_000}, True, False),  # Bloqueado: no avisa hace 30 s.
        (None, True, False),
    ],
)
def test_disponibilidad(salud, conectada, disponible):
    broker = Broker()
    broker.llega(temas.CAPTURA_ESTADO, {"sesion_id": 4, "inicio": 5})
    if salud:
        broker.llega(temas.salud("captura"), salud)
    broker.conectada = conectada
    assert broker.grabadora.disponible is disponible
    assert (broker.grabadora.estado is not None) is disponible


# --- Reglas ---


class SinSesiones:
    def sesion(self, _sesion_id):
        return None


def test_la_antena_y_la_habitacion_salen_de_la_configuracion():
    broker = Broker({"correcta": True, "sesion_id": 1})
    casa = {"c6-1": SensorDeCasa("Mesa", "externa", "Salón", "deteccion")}
    sesiones = Sesiones(SinSesiones(), broker.grabadora, lambda: casa)
    etiquetas = [{"nombre": "vacía", "tipo": "situacion"}]
    assert sesiones.iniciar("x", None, etiquetas, [SensorElegido("c6-1", "router", 2.5)]) == 1
    assert broker.ordenes[0]["sensores"] == [
        {"sensor_id": "c6-1", "habitacion": "Salón", "antena": "externa", "modo": "router",
         "distancia_m": 2.5}
    ]  # fmt: skip
    with pytest.raises(DatoNoValido, match="c6-9"):
        sesiones.iniciar("x", None, etiquetas, [SensorElegido("c6-9", "router", None)])


def test_no_se_ordena_nada_sobre_una_sesion_que_no_existe():
    broker = Broker()
    sesiones = Sesiones(SinSesiones(), broker.grabadora, dict)
    for accion in (
        lambda: sesiones.eliminar(9),
        lambda: sesiones.corregir(9, "x", None, []),
        lambda: sesiones.instante(9, "c6-1", 0),
        lambda: sesiones.comparar(9, 8),
    ):
        with pytest.raises(SesionDesconocida):
            accion()
    assert broker.ordenes == []
    assert EliminarSesion(orden_id=uuid4(), sesion_id=1).accion == "eliminar"


def sesion(etiquetas=("vacía",), sensores=None, algoritmos=()):
    base = {"habitacion": "Salón", "antena": "integrada", "modo": "router", "distancia_m": None}
    return {
        "etiquetas": [{"nombre": n} for n in etiquetas],
        "sensores": [{"id": i} | base | c for i, c in (sensores or {"c6-1": {}}).items()],
        "algoritmos": [
            {"nombre": n, "version": v, "parametros": p, "resultados": 1} for n, v, p in algoritmos
        ],
    }


def test_sesiones_iguales_no_tienen_diferencias():
    igual = sesion(algoritmos=[("propio", "1", {"umbral": 1})])
    resultado = diferencias(igual, igual)
    vacio = {"solo_a": [], "solo_b": []}
    assert resultado == {
        "etiquetas": vacio, "sensores": vacio | {"cambios": []}, "algoritmos": [],
        "escalas_distintas": False,
    }  # fmt: skip


def test_diferencias():
    a = sesion(["vacía"], {"c6-1": {}, "c6-2": {}}, [("propio", "1", {"umbral": 1})])
    b = sesion(["andando"], {"c6-1": {"antena": "externa"}}, [("propio", "1", {"umbral": 2})])
    resultado = diferencias(a, b)
    assert resultado["etiquetas"] == {"solo_a": ["vacía"], "solo_b": ["andando"]}
    assert resultado["sensores"] == {
        "solo_a": ["c6-2"], "solo_b": [],
        "cambios": [{"sensor": "c6-1", "campo": "antena", "a": "integrada", "b": "externa"}],
    }  # fmt: skip
    assert resultado["algoritmos"][0]["b"] == [{"version": "1", "parametros": {"umbral": 2}}]
    assert resultado["escalas_distintas"] is False
    c = sesion(algoritmos=[("propio", "2", {"umbral": 1})])
    assert diferencias(a, c)["escalas_distintas"] is True


def test_si_falta_un_algoritmo_no_son_escalas_distintas():
    con, sin = sesion(algoritmos=[("propio", "1", {"umbral": 1})]), sesion()
    resultado = diferencias(con, sin)
    assert resultado["algoritmos"] and resultado["escalas_distintas"] is False


def test_que_se_esta_grabando():
    class Archivo:
        def nombre(self, sesion_id):
            return {4: "Paseo"}[sesion_id]

    broker = Broker()
    sesiones = Sesiones(Archivo(), broker.grabadora, dict, hora=lambda: 7)
    parada = sesiones.grabacion()
    assert parada == {"disponible": False, "estado": None, "nombre": None, "hora": 7}
    broker.llega(temas.salud("captura"), SALUD)
    broker.llega(temas.CAPTURA_ESTADO, {"sesion_id": 4, "inicio": 5})
    en_curso = sesiones.grabacion()
    assert en_curso["disponible"] and en_curso["nombre"] == "Paseo"
    assert en_curso["estado"]["inicio"] == 5
