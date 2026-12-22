"""La salud con todos los módulos en marcha, parando uno a uno y el broker (CU-07)."""

import signal
import subprocess

import pytest

import conftest
from contratos import temas
from contratos.mensajes import SaludModulo
from pruebas.test_captura_simulador import Laboratorio, esperar
from pruebas.test_panel_vivo import cerrar_panel, lanzar_panel

pytestmark = pytest.mark.integracion


@pytest.fixture
def laboratorio(broker, conectar, tmp_path):
    laboratorio = Laboratorio(broker, conectar("panel"), tmp_path)
    yield laboratorio
    for proceso in laboratorio.procesos:
        proceso.kill()
        proceso.wait()


def estados(cliente):
    respuesta = cliente.get("/api/salud")
    assert respuesta.status_code == 200
    datos = respuesta.json()
    return {m["nombre"]: m["estado"] for m in datos["modulos"]} | {
        "broker": datos["broker"]["estado"],
        "sensores": {s["id"]: s["estado"] for s in datos["sensores"] or []},
    }


def registrar(cliente, sensor, uso):
    datos = {"id": sensor, "nombre": sensor, "uso": uso, "antena": "integrada"}
    assert cliente.post("/api/configuracion/sensores", json=datos).is_success


def test_caidas_y_recuperaciones(laboratorio):
    laboratorio.panel.suscribir(temas.salud("panel"))
    modulos = {m: laboratorio.lanzar(m) for m in ("ingesta", "captura", "analisis")}
    proceso, cliente = lanzar_panel(laboratorio)
    registrar(cliente, "sim-1", "deteccion")
    registrar(cliente, "sim-lab", "laboratorio")
    simulador = laboratorio.simular(600, velocidad=1)
    todo = dict.fromkeys(("ingesta", "captura", "analisis", "panel", "simulador", "broker"),
                         "funciona")  # fmt: skip
    todo["sensores"] = {"sim-1": "funciona", "sim-lab": "funciona"}
    esperar(lambda: estados(cliente) == todo)

    # A la fuerza, como si fallara: solo cae él, y al volver se nota.
    modulos["captura"].kill()
    esperar(lambda: estados(cliente) == todo | {"captura": "caido"})
    laboratorio.lanzar("captura")
    esperar(lambda: estados(cliente) == todo)

    # Sin ingesta no se puede afirmar nada de los sensores.
    modulos["ingesta"].send_signal(signal.SIGTERM)
    perdidos = {"sim-1": "desconocido", "sim-lab": "desconocido"}
    esperar(lambda: estados(cliente) == todo | {"ingesta": "caido", "sensores": perdidos})

    simulador.send_signal(signal.SIGTERM)
    esperar(lambda: "simulador" not in estados(cliente))

    def publicado():
        valores = laboratorio.panel.valores(temas.salud("panel"))
        return SaludModulo.model_validate_json(valores[-1]).estado

    assert publicado() == "funciona"
    cerrar_panel(laboratorio, proceso)
    esperar(lambda: publicado() == "caido")


def test_sin_broker_la_seccion_sigue_abriendo(broker, tmp_path):
    """Con un broker propio, para poder pararlo sin afectar a las demás pruebas."""
    carpeta, _, _, claves = broker
    puerto = conftest.puerto_libre()
    ajustes = (carpeta / "mosquitto.conf").read_text().replace(str(broker[2]), str(puerto))
    ajustes = ajustes.replace(
        f"persistence_location {carpeta}/", f"persistence_location {tmp_path}/"
    )
    assert str(tmp_path) in ajustes
    (tmp_path / "mosquitto.conf").write_text(ajustes)

    def arrancar():
        return subprocess.Popen([conftest.MOSQUITTO, "-c", str(tmp_path / "mosquitto.conf")],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip

    laboratorio = Laboratorio((carpeta, None, puerto, claves), None, tmp_path)
    mosquitto = arrancar()
    try:
        laboratorio.lanzar("ingesta")
        proceso, cliente = lanzar_panel(laboratorio)
        esperar(lambda: estados(cliente)["ingesta"] == "funciona")
        assert estados(cliente)["captura"] == "desconocido"  # Quizá aún esté arrancando.

        mosquitto.terminate()
        mosquitto.wait(5)
        esperar(lambda: estados(cliente)["broker"] == "caido")
        assert {estados(cliente)[m] for m in ("ingesta", "captura", "analisis")} == {"desconocido"}

        mosquitto = arrancar()
        esperar(lambda: estados(cliente)["ingesta"] == "funciona", 30)
        assert estados(cliente)["broker"] == "funciona"
        cerrar_panel(laboratorio, proceso)
    finally:
        for p in (*laboratorio.procesos, mosquitto):
            p.kill()
            p.wait()
