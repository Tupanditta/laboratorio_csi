"""El laboratorio con todo en marcha: del simulador al navegador (CU-15)."""

import json
import signal
import socket
import threading
import time

import httpx
import pytest

from contratos import temas
from panel.acceso.datos import Almacen
from panel.acceso.logica import Acceso
from panel.comun.seccion import Papel
from pruebas.test_captura_simulador import Laboratorio, esperar, parar

pytestmark = pytest.mark.integracion
CLAVE = "Clave-Falsa"


@pytest.fixture
def laboratorio(broker, conectar, tmp_path):
    laboratorio = Laboratorio(broker, conectar("ingesta"), tmp_path)
    yield laboratorio
    for proceso in laboratorio.procesos:
        proceso.kill()
        proceso.wait()


def lanzar_panel(laboratorio):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    laboratorio.entorno["LAB_PANEL_PUERTO"] = str(puerto)
    laboratorio.entorno.pop("LAB_PANEL_ORIGEN", None)
    Acceso(Almacen(laboratorio.datos / "acceso.db")).crear_cuenta(
        "admin", Papel.ADMINISTRADOR, CLAVE
    )
    origen = f"http://127.0.0.1:{puerto}"
    cliente = httpx.Client(base_url=origen, headers={"Origin": origen}, timeout=5)
    proceso = laboratorio.lanzar("panel", espera="Uvicorn running")
    entrada = cliente.post("/api/acceso/entrar", json={"nombre": "admin", "contrasena": CLAVE})
    # La cookie es solo para HTTPS: aquí se copia a mano.
    cliente.headers["Cookie"] = f"__Host-sesion={entrada.cookies['__Host-sesion']}"
    return proceso, cliente


def cerrar_panel(laboratorio, proceso):
    """Uvicorn termina de forma ordenada y después repite la señal que recibió."""
    proceso.send_signal(signal.SIGTERM)
    assert proceso.wait(10) == -signal.SIGTERM
    assert "Finished server process" in (laboratorio.datos / "panel").read_text()


class Navegador(threading.Thread):
    """Mira un sensor en vivo y anota cuándo recibe cada cosa."""

    def __init__(self, cliente, sensor):
        super().__init__(daemon=True)
        self.eventos = []
        self._cliente, self._sensor = cliente, sensor
        self.start()

    def run(self):
        try:
            with self._cliente.stream("GET", f"/api/laboratorio/{self._sensor}/vivo") as flujo:
                tipo = None
                for linea in flujo.iter_lines():
                    if linea.startswith("event: "):
                        tipo = linea[7:]
                    elif linea.startswith("data: "):
                        self.eventos.append((time.time() * 1000, tipo, json.loads(linea[6:])))
        except httpx.HTTPError:
            pass  # El panel se ha cerrado.

    def de(self, clave):
        return [
            (llegada, dato)
            for llegada, tipo, datos in list(self.eventos)
            if tipo == "datos"
            for dato in datos[clave]
        ]


def test_del_simulador_al_navegador(laboratorio):
    modulos = [laboratorio.lanzar(m) for m in ("ingesta", "captura", "analisis")]
    proceso, cliente = lanzar_panel(laboratorio)
    simulador = laboratorio.simular(16, velocidad=2)
    esperar(lambda: any(s["id"] == "sim-lab" for s in cliente.get("/api/laboratorio").json()[
        "sensores"]))  # fmt: skip
    propio, espectre = Navegador(cliente, "sim-lab"), Navegador(cliente, "sim-1")
    assert simulador.wait(20) == 0
    time.sleep(0.5)

    sensores = {s["id"]: s for s in cliente.get("/api/laboratorio").json()["sensores"]}
    assert sensores["sim-1"]["algoritmos"]["espectre"]["parametros"] == {"umbral": 0.5}
    assert sensores["sim-1"]["estado"]["conectado"] is False

    trazas, lotes, lecturas = propio.de("trazas"), propio.de("csi"), espectre.de("lecturas")
    assert len(trazas) > 20 and len(lotes) > 20 and len(lecturas) > 10
    assert len(trazas[0][1]["pasos"]) == 6
    # RNF-26: menos de 1 s, con al menos 4 actualizaciones por segundo.
    for llegadas in (trazas, lotes, lecturas):
        assert max(llegada - dato["instante"] for llegada, dato in llegadas) < 1000
    momentos = sorted({llegada for llegada, _ in trazas})
    por_segundo = (len(momentos) - 1) / (momentos[-1] - momentos[0]) * 1000
    assert por_segundo >= 4

    # El panel se cierra aunque haya alguien mirando.
    inicio = time.monotonic()
    cerrar_panel(laboratorio, proceso)
    assert time.monotonic() - inicio < 8
    propio.join(5)
    assert not propio.is_alive()
    for modulo in modulos:
        parar(modulo)


def test_sigue_mostrando_lecturas_sin_analisis_y_tras_mensajes_rotos(laboratorio):
    ingesta = laboratorio.lanzar("ingesta")
    proceso, cliente = lanzar_panel(laboratorio)
    navegador = Navegador(cliente, "sim-1")
    esperar(lambda: navegador.eventos and navegador.eventos[-1][2].get("broker"))
    laboratorio.panel.mqtt.publish(temas.lectura_sensor("sim-1"), b"roto")
    simulador = laboratorio.simular(20, velocidad=10)
    assert simulador.wait(20) == 0
    esperar(lambda: len(navegador.de("lecturas")) > 10)
    assert "Mensaje descartado" in (laboratorio.datos / "panel").read_text()
    cerrar_panel(laboratorio, proceso)
    parar(ingesta)
