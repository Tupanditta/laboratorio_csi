"""El simulador contra un Mosquitto real."""

import os
import signal
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest

from contratos import temas
from contratos.csi import decodificar
from contratos.mensajes import SaludModulo
from simulador.conexion import ErrorDeBroker, conectar_placa
from simulador.config import Config
from simulador.ejecutor import ejecutar
from simulador.escenarios import LABORATORIO

pytestmark = pytest.mark.integracion
CODE = Path(__file__).resolve().parents[2]
SALUD = temas.salud("simulador")


def tema(sensor, sufijo):
    return temas.de_placa(sensor, sufijo)


@pytest.fixture
def config(broker):
    _, _, puerto, claves = broker
    return Config("127.0.0.1", puerto, claves["simulador"])


@pytest.fixture
def ingesta(conectar):
    cliente = conectar("ingesta")
    cliente.suscribir(f"{temas.SENSORES}/#")
    # Lo retenido de otras pruebas llega al suscribirse: aquí solo interesa lo nuevo.
    time.sleep(0.2)
    cliente.recibidos.clear()
    return cliente


def test_dos_sensores_publican_como_las_placas(config, ingesta, conectar):
    panel = conectar("panel")
    panel.suscribir(SALUD)
    ejecutar(config, "movimiento", ["sim-1", "sim-2"], 1, 40, velocidad=40, mostrar=lambda _: None)
    for sensor in ("sim-1", "sim-2"):
        assert ingesta.esperar(tema(sensor, temas.STATUS), "offline")
        assert ingesta.valores(tema(sensor, temas.STATUS)) == ["online", "offline"]
        assert ingesta.valores(tema(sensor, temas.CALIBRATING)) == ["ON", "OFF"]
        assert "ON" in ingesta.valores(tema(sensor, temas.MOTION))
        assert len(ingesta.valores(tema(sensor, temas.MOVEMENT))) == 120  # 30 s a 4 por segundo.
    assert panel.esperar(SALUD, "")
    primero, *_, ultimo = panel.valores(SALUD)
    assert SaludModulo.model_validate_json(primero).estado == "funciona"
    assert ultimo == ""


def test_el_sensor_de_laboratorio_envia_csi(config, ingesta):
    sensores = ["sim-1", LABORATORIO]
    ejecutar(config, "movimiento", sensores, 1, 20, velocidad=20, mostrar=lambda _: None)
    assert ingesta.esperar(tema(LABORATORIO, temas.STATUS), "offline")
    csi = tema(LABORATORIO, temas.CSI_BRUTO)
    recibidos = [decodificar(valor) for t, valor, _ in ingesta.recibidos if t == csi]
    assert [lote.secuencia for lote in recibidos] == list(range(80))


def test_el_apagon_lo_anuncia_el_broker(config, ingesta):
    """La placa calla: el `offline` llega por el testamento, al vencer el keepalive."""
    placa = conectar_placa(replace(config, keepalive_s=1), "sim-1")
    assert ingesta.esperar(tema("sim-1", temas.STATUS), "online")
    placa.enmudecer()
    assert ingesta.valores(tema("sim-1", temas.STATUS)) == ["online"]
    # Mosquitto revisa los keepalive cada pocos segundos, no al instante.
    assert ingesta.esperar(tema("sim-1", temas.STATUS), "offline", segundos=15)


def test_deja_un_movimiento_retenido(config, ingesta, conectar):
    ejecutar(config, "retenidos", ["sim-2"], 1, 40, velocidad=40, mostrar=lambda _: None)
    assert ingesta.esperar(tema("sim-2", temas.STATUS), "offline")
    tardio = conectar("ingesta")
    tardio.suscribir(f"{temas.SENSORES}/sim-2/#")
    assert tardio.esperar(tema("sim-2", temas.MOTION), "ON")
    assert tardio.esperar(tema("sim-2", temas.STATUS), "offline")
    assert all(retenido for *_, retenido in tardio.recibidos)


def test_errores_de_conexion(config):
    with pytest.raises(ErrorDeBroker, match="rechaza"):
        ejecutar(replace(config, clave="mala"), "movimiento", ["sim-1"], 1, 1)
    with pytest.raises(ErrorDeBroker, match="No hay broker"):
        ejecutar(replace(config, puerto=1), "movimiento", ["sim-1"], 1, 1)


@pytest.mark.parametrize("senal", [signal.SIGINT, signal.SIGTERM])
def test_linea_de_ordenes_se_cierra_bien(config, ingesta, senal):
    entorno = os.environ | {
        "LAB_MQTT_HOST": config.host,
        "LAB_MQTT_PUERTO": str(config.puerto),
        "LAB_MQTT_CLAVE_SIMULADOR": config.clave,
    }
    proceso = subprocess.Popen(
        [sys.executable, "-m", "simulador", "movimiento", "--sensores", "1"],
        cwd=CODE, env=entorno, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )  # fmt: skip
    try:
        assert ingesta.esperar(tema("sim-1", temas.CALIBRATING), "ON")
        proceso.send_signal(senal)
        salida, errores = proceso.communicate(timeout=10)
    finally:
        proceso.kill()
    assert (proceso.returncode, errores) == (0, "")
    assert "sim-1  empieza a calibrar" in salida
    assert ingesta.esperar(tema("sim-1", temas.STATUS), "offline")


def test_hace_falta_algun_sensor():
    orden = [sys.executable, "-m", "simulador", "movimiento", "--sensores", "0"]
    proceso = subprocess.run(orden, cwd=CODE, capture_output=True, text=True)
    assert proceso.returncode == 2
    assert "--laboratorio" in proceso.stderr
