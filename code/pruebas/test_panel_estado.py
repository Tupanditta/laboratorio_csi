"""El estado de la casa: de lo que guarda la ingesta a lo que ve el residente (CU-03)."""

import json
import threading
import time

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from contratos import temas
from ingesta.datos import Almacen as AlmacenIngesta
from ingesta.logica import EstadoCambiado, EventoAbierto, EventoCerrado, Motivo
from panel import configuracion, estado
from panel.comun.seccion import Papel
from panel.config import Config
from panel.configuracion.datos import Antena, Uso
from panel.configuracion.logica import Casa
from pruebas.test_captura_simulador import esperar
from pruebas.test_panel_vivo import cerrar_panel, laboratorio, lanzar_panel  # noqa: F401


@pytest.fixture
def cliente(tmp_path):
    config = Config(tmp_path)
    configuracion.crear(config).arrancar()  # Como al abrir el panel por primera vez.
    seccion = estado.crear(config)
    assert seccion.papel is Papel.RESIDENTE
    app = FastAPI()
    app.include_router(seccion.rutas, prefix="/api/estado")
    return TestClient(app)


@pytest.fixture
def casa(tmp_path):
    almacen = configuracion.Almacen(tmp_path / "casa.db")
    return Casa(almacen, None, lambda: 1000)


@pytest.fixture
def ingesta(tmp_path):
    almacen = AlmacenIngesta(tmp_path / "eventos.db")
    yield almacen
    almacen.cerrar()


def ver(cliente):
    respuesta = cliente.get("/api/estado")
    assert respuesta.status_code == 200
    return respuesta.json()["habitaciones"]


def test_solo_habitaciones_con_sensor_de_deteccion(cliente, casa, ingesta):
    assert ver(cliente) == []
    nombres = ("Salón", "Cocina", "Baño", "Estudio", "Trastero")
    salon, cocina, _vacia, estudio, trastero = (casa.crear_habitacion(n) for n in nombres)
    for sensor, uso, habitacion in (
        ("c6-1", Uso.DETECCION, salon),
        ("c6-2", Uso.DETECCION, cocina),
        ("c6-3", Uso.LABORATORIO, estudio),
        ("c6-4", Uso.DETECCION, trastero),
    ):
        casa.registrar_sensor(sensor, sensor, uso, Antena.INTEGRADA)
        casa.asignar(sensor, habitacion.id)
    casa.cambiar_sensor("c6-4", activo=False)

    ahora = time.time_ns() // 10**6
    ingesta.aplicar([
        EventoAbierto("a", "c6-1", ahora - 9000, False),
        EventoCerrado("a", "c6-1", ahora - 8000, Motivo.NORMAL, None, None),
        EventoAbierto("b", "c6-1", ahora - 5000, True),
        EstadoCambiado("c6-1", True, False, True, 0.7, ahora),
    ])  # fmt: skip
    assert ver(cliente) == [
        {"id": cocina.id, "nombre": "Cocina", "estado": "sin_datos",
         "desde": None, "estimado": False},
        {"id": salon.id, "nombre": "Salón", "estado": "movimiento",
         "desde": ahora - 5000, "estimado": True},
    ]  # fmt: skip
    ingesta.aplicar([
        EventoCerrado("b", "c6-1", ahora - 1000, Motivo.NORMAL, None, None),
        EstadoCambiado("c6-1", True, False, False, 0.1, ahora),
    ])  # fmt: skip
    assert (ver(cliente)[1]["estado"], ver(cliente)[1]["desde"]) == ("sin_movimiento", ahora - 1000)


@pytest.mark.parametrize("base", ["casa.db", "eventos.db"])
@pytest.mark.parametrize("como", ["no existe", "dañada"])
def test_si_falta_una_base_no_esta_disponible(cliente, ingesta, tmp_path, base, como):
    assert ver(cliente) == []
    for archivo in tmp_path.glob(f"{base}*"):
        archivo.unlink()
    if como == "dañada":
        (tmp_path / base).write_bytes(b"esto no es una base" * 100)
    respuesta = cliente.get("/api/estado")
    assert (respuesta.status_code, respuesta.json()) == (503, {"detail": "No disponible"})


@pytest.mark.integracion
def test_del_sensor_al_residente(laboratorio, conectar):  # noqa: F811
    """RNF-01: menos de 3 s desde que el mensaje llega al broker."""
    ingesta = laboratorio.lanzar("ingesta")
    proceso, cliente = lanzar_panel(laboratorio)
    ruta = "/api/configuracion"
    salon = cliente.post(f"{ruta}/habitaciones", json={"nombre": "Salón"}).json()["id"]
    sensor = {"id": "sim-1", "nombre": "Mesa", "uso": "deteccion", "antena": "integrada"}
    assert cliente.post(f"{ruta}/sensores", json=sensor).is_success
    assert cliente.put(
        f"{ruta}/sensores/sim-1/asignacion", json={"habitacion_id": salon}
    ).is_success

    vistos = []

    def mirar():
        try:
            with cliente.stream("GET", "/api/estado/vivo", timeout=30) as flujo:
                for linea in flujo.iter_lines():
                    if linea.startswith("data: "):
                        (habitacion,) = json.loads(linea[6:])["habitaciones"]
                        vistos.append(habitacion["estado"])
        except httpx.HTTPError:
            pass  # El panel se ha cerrado.

    navegador = threading.Thread(target=mirar, daemon=True)
    navegador.start()
    esperar(lambda: vistos == ["sin_datos"])
    placa = conectar("simulador")

    def publicar(sufijo, valor):
        placa.mqtt.publish(temas.de_placa("sim-1", sufijo), valor, qos=1).wait_for_publish(5)

    publicar(temas.STATUS, "online")
    publicar(temas.CALIBRATING, "OFF")
    for valor, estado_esperado in (("OFF", "sin_movimiento"), ("ON", "movimiento")):
        publicar(temas.MOTION, valor)
        inicio = time.monotonic()
        esperar(lambda e=estado_esperado: vistos[-1] == e, 3)
        assert time.monotonic() - inicio < 3
    publicar(temas.CALIBRATING, "ON")
    esperar(lambda: vistos[-1] == "calibrando", 3)
    publicar(temas.CALIBRATING, "OFF")
    publicar(temas.MOTION, "ON")
    esperar(lambda: vistos[-1] == "movimiento", 3)

    # Si la ingesta muere, deja guardado un movimiento que ya no se puede asegurar.
    ingesta.kill()
    esperar(lambda: vistos[-1] == "sin_datos", 20)
    cerrar_panel(laboratorio, proceso)
    navegador.join(5)
    assert not navegador.is_alive()
