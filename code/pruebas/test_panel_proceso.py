"""El panel como proceso real: puerto, arranque y cierre."""

import json
import os
import signal
import socket
import subprocess
import sys
import time
from http.client import HTTPConnection
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]


def test_arranca_escucha_solo_en_local_y_se_cierra(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    entorno = os.environ | {
        "LAB_DIR_DATOS": str(tmp_path), "LAB_PANEL_PUERTO": str(puerto),
        "LAB_MQTT_HOST": "127.0.0.1", "LAB_MQTT_PUERTO": "1",  # Sin broker también arranca.
        "LAB_MQTT_CLAVE_PANEL": "clave-falsa-123",
    }  # fmt: skip
    entorno.pop("LAB_PANEL_ORIGEN", None)
    proceso = subprocess.Popen(
        [sys.executable, "-m", "panel"], cwd=CODE, env=entorno,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )  # fmt: skip
    try:
        limite = time.monotonic() + 15
        while True:
            try:
                socket.create_connection(("127.0.0.1", puerto), 0.2).close()
                break
            except OSError:
                assert proceso.poll() is None and time.monotonic() < limite
                time.sleep(0.05)
        conexion = HTTPConnection("127.0.0.1", puerto, timeout=5)
        conexion.request("GET", "/api/acceso/yo")
        respuesta = conexion.getresponse()
        assert respuesta.status == 401
        assert "iniciar sesión" in json.loads(respuesta.read())["detail"]
        conexion.close()
        proceso.send_signal(signal.SIGTERM)
        salida, _ = proceso.communicate(timeout=10)
    finally:
        proceso.kill()
    assert f"http://127.0.0.1:{puerto}" in salida
    assert "Traceback" not in salida
