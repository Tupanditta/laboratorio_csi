"""Comprueba con un Mosquitto real el acceso y los permisos (RNF-15)."""

import importlib.util
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import paho.mqtt.client as mqtt
import pytest
from paho.mqtt.enums import CallbackAPIVersion

pytestmark = pytest.mark.integracion
MOSQUITTO = shutil.which("mosquitto") or shutil.which("mosquitto", path="/usr/sbin")
SCRIPT = Path(__file__).resolve().parents[1] / "despliegue/broker/preparar_local.py"
ESPERA = 5


def _cargar_script():
    spec = importlib.util.spec_from_file_location("preparar_local", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="module")
def broker(tmp_path_factory):
    if MOSQUITTO is None:
        pytest.skip("Mosquitto no está instalado")
    carpeta = tmp_path_factory.mktemp("broker")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    env = carpeta / "variables"
    claves = _cargar_script().preparar(carpeta, env, puerto)
    with (carpeta / "registro").open("w") as registro:
        proceso = subprocess.Popen(
            [MOSQUITTO, "-c", str(carpeta / "mosquitto.conf")], stdout=registro, stderr=registro
        )
    try:
        limite = time.monotonic() + ESPERA
        while True:
            try:
                socket.create_connection(("127.0.0.1", puerto), 0.2).close()
                break
            except OSError:
                if proceso.poll() is not None or time.monotonic() > limite:
                    pytest.fail((carpeta / "registro").read_text())
                time.sleep(0.02)
        yield carpeta, env, puerto, claves
    finally:
        proceso.terminate()
        proceso.wait(ESPERA)


class Cliente:
    def __init__(self, puerto, usuario=None, clave=None):
        self.recibidos, self.motivo, self.publicacion = [], None, None
        self._conectado, self._suscrito = threading.Event(), threading.Event()
        self._publicado, self._mensaje = threading.Event(), threading.Condition()
        self.mqtt = mqtt.Client(CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)
        if usuario:
            self.mqtt.username_pw_set(usuario, clave)
        self.mqtt.on_connect = self._al_conectar
        self.mqtt.on_subscribe = lambda *_: self._suscrito.set()
        self.mqtt.on_publish = self._al_publicar
        self.mqtt.on_message = self._al_recibir
        self.mqtt.connect("127.0.0.1", puerto)
        self.mqtt.loop_start()
        assert self._conectado.wait(ESPERA)

    def _al_conectar(self, _c, _u, _f, motivo, _p):
        self.motivo = motivo
        self._conectado.set()

    def _al_publicar(self, _c, _u, _mid, motivo, _p):
        self.publicacion = motivo
        self._publicado.set()

    def _al_recibir(self, _c, _u, mensaje):
        with self._mensaje:
            self.recibidos.append(mensaje.topic)
            self._mensaje.notify_all()

    def suscribir(self, tema):
        self._suscrito.clear()
        self.mqtt.subscribe(tema, qos=1)
        assert self._suscrito.wait(ESPERA)

    def puede_publicar(self, tema):
        self._publicado.clear()
        self.mqtt.publish(tema, "x", qos=1)
        assert self._publicado.wait(ESPERA)
        return not self.publicacion.is_failure

    def esperar(self, tema):
        with self._mensaje:
            return self._mensaje.wait_for(lambda: tema in self.recibidos, ESPERA)

    def cerrar(self):
        self.mqtt.disconnect()
        self.mqtt.loop_stop()


@pytest.fixture
def conectar(broker):
    _, _, puerto, claves = broker
    abiertos = []

    def _conectar(usuario=None, clave=None):
        cliente = Cliente(puerto, usuario, clave or claves.get(usuario))
        abiertos.append(cliente)
        return cliente

    yield _conectar
    for cliente in abiertos:
        cliente.cerrar()


@pytest.mark.parametrize(("usuario", "clave"), [(None, None), ("ingesta", "mala"), ("nadie", "x")])
def test_rechaza_conexiones_sin_credenciales_validas(conectar, usuario, clave):
    assert conectar(usuario, clave).motivo.is_failure


@pytest.mark.parametrize(
    ("usuario", "tema", "permitido"),
    [
        ("c6-1", "lab/sensores/c6-1/status", True),
        ("c6-1", "lab/sensores/c6-2/status", False),
        ("c6-1", "lab/v1/sensor/c6-1/estado", False),
        ("simulador", "lab/sensores/sim-1/status", True),
        ("simulador", "lab/sensores/c6-1/status", False),
        ("ingesta", "lab/v1/sensor/c6-1/estado", True),
        ("ingesta", "lab/v1/salud/ingesta", True),
        ("ingesta", "lab/v1/salud/panel", False),
        ("ingesta", "lab/sensores/c6-1/status", False),
        ("panel", "lab/v1/captura/orden", True),
        ("panel", "lab/v1/sensor/c6-1/estado", False),
    ],
)
def test_permisos_de_publicacion(conectar, usuario, tema, permitido):
    cliente = conectar(usuario)
    assert not cliente.motivo.is_failure
    assert cliente.puede_publicar(tema) is permitido


def test_permisos_de_lectura(conectar):
    """El panel recibe los mensajes internos, pero no los de las placas."""
    panel, ingesta, placa = conectar("panel"), conectar("ingesta"), conectar("c6-1")
    panel.suscribir("lab/#")
    ingesta.suscribir("lab/#")
    assert placa.puede_publicar("lab/sensores/c6-1/status")
    assert ingesta.esperar("lab/sensores/c6-1/status")
    # Este mensaje es posterior: si llega y el anterior no, es que se denegó.
    assert ingesta.puede_publicar("lab/v1/sensor/c6-1/estado")
    assert panel.esperar("lab/v1/sensor/c6-1/estado")
    assert "lab/sensores/c6-1/status" not in panel.recibidos
    assert "lab/v1/sensor/c6-1/estado" not in ingesta.recibidos


def test_archivos_privados_y_claves_cifradas(broker):
    carpeta, env, _, claves = broker
    for archivo in (env, carpeta / "claves", carpeta / "mosquitto.conf"):
        assert archivo.stat().st_mode & 0o077 == 0, archivo
    cifradas = (carpeta / "claves").read_text()
    assert claves and all(clave not in cifradas for clave in claves.values())
