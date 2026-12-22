"""Todo en marcha: simulador → broker → ingesta, captura y análisis → captura.db (CU-08)."""

import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

from analisis.movimiento import Parametros
from analisis.sesion import analizar
from contratos import temas
from contratos.csi import decodificar
from contratos.mensajes import EstadoCaptura, RespuestaCaptura, TrazaAlgoritmo

pytestmark = pytest.mark.integracion
CODE = Path(__file__).resolve().parents[1]
SENSORES = ("sim-1", "sim-lab")


def esperar(condicion, segundos=15):
    limite = time.monotonic() + segundos
    while not (valor := condicion()):
        assert time.monotonic() < limite, "No ha ocurrido a tiempo"
        time.sleep(0.05)
    return valor


class Laboratorio:
    def __init__(self, broker, panel, datos):
        _, _, puerto, claves = broker
        self.datos, self.panel, self.procesos = datos, panel, []
        self.entorno = os.environ | {
            "LAB_MQTT_HOST": "127.0.0.1", "LAB_MQTT_PUERTO": str(puerto),
            "LAB_DIR_DATOS": str(datos),
        }  # fmt: skip
        self.entorno |= {f"LAB_MQTT_CLAVE_{m.upper()}": clave for m, clave in claves.items()}

    def lanzar(self, *orden, espera="Conectado al broker"):
        with (self.datos / orden[0]).open("a") as salida:
            proceso = subprocess.Popen(
                [sys.executable, "-m", *orden], cwd=CODE, env=self.entorno,
                stdout=salida, stderr=salida,
            )  # fmt: skip
        self.procesos.append(proceso)
        if orden[0] != "simulador":
            esperar(lambda: espera in (self.datos / orden[0]).read_text())
        return proceso

    def simular(self, segundos, velocidad=20):
        return self.lanzar(
            "simulador", "movimiento", "--sensores", "1", "--laboratorio",
            "--duracion", str(segundos), "--velocidad", str(velocidad),
        )  # fmt: skip

    def ordenar(self, accion, **datos):
        self.panel.recibidos.clear()
        orden = {"accion": accion, "orden_id": str(uuid.uuid4())} | datos
        self.panel.mqtt.publish(temas.CAPTURA_ORDEN, json.dumps(orden), qos=1)
        assert self.panel.esperar(temas.CAPTURA_RESPUESTA)
        return RespuestaCaptura.model_validate_json(self.panel.valores(temas.CAPTURA_RESPUESTA)[0])

    def iniciar(self):
        """Repite la orden hasta que consten conectados los sensores."""
        sensores = [
            {"sensor_id": s, "habitacion": "Salón", "antena": "integrada", "modo": "router"}
            for s in SENSORES
        ]
        situacion = {"nombre": "una persona andando", "tipo": "situacion"}
        datos = {"nombre": "Prueba", "etiquetas": [situacion], "sensores": sensores}
        return esperar(lambda: self.ordenar("iniciar", **datos).sesion_id)

    def estado(self):
        valores = self.panel.valores(temas.CAPTURA_ESTADO)
        return EstadoCaptura.model_validate_json(valores[-1]) if valores else EstadoCaptura()

    def consultar(self, base, sql):
        db = sqlite3.connect(self.datos / base, timeout=5)
        try:
            return db.execute(sql).fetchall()
        finally:
            db.close()

    def eventos(self):
        """Cuántas evaluaciones tuvo cada evento. La hora real cambia; esto, no."""
        return self.consultar(
            "eventos.db",
            """SELECT round(puntuacion_media, 6), round(puntuacion_max, 6), motivo_cierre
               FROM evento_movimiento ORDER BY inicio""",
        )


@pytest.fixture
def crear(broker, conectar, tmp_path):
    creados = []

    def _crear(nombre):
        panel = conectar("panel")
        panel.suscribir("lab/v1/captura/#")
        (tmp_path / nombre).mkdir()
        creados.append(Laboratorio(broker, panel, tmp_path / nombre))
        return creados[-1]

    yield _crear
    for laboratorio in creados:
        for proceso in laboratorio.procesos:
            proceso.kill()
            proceso.wait()


def parar(proceso):
    proceso.send_signal(signal.SIGTERM)
    assert proceso.wait(15) == 0


def test_grabar_no_pierde_datos_ni_cambia_los_eventos(crear):
    """RNF-18 y RNF-27, y además sin `analisis` en marcha."""
    sin = crear("sin")
    ingesta = sin.lanzar("ingesta")
    assert sin.simular(80).wait(30) == 0
    esperar(lambda: sin.eventos() and None not in [m for *_, m in sin.eventos()])
    parar(ingesta)

    con = crear("con")
    ingesta, captura = con.lanzar("ingesta"), con.lanzar("captura")
    simulador = con.simular(80)
    sesion = con.iniciar()
    assert simulador.wait(30) == 0
    time.sleep(0.5)
    assert con.ordenar("detener", sesion_id=sesion).correcta
    esperar(lambda: None not in [m for *_, m in con.eventos()])
    parar(captura)
    parar(ingesta)
    assert con.eventos() == sin.eventos() != []

    assert con.consultar("captura.db", "SELECT estado FROM sesion") == [("completa",)]
    # La configuración de ESPectre también queda guardada (RF-14).
    assert con.consultar("captura.db", "SELECT nombre, parametros FROM sesion_algoritmo") == [
        ("espectre", '{"umbral":0.5}')
    ]
    for tabla in ("lectura", "lote_csi"):
        ((total, ultima),) = con.consultar(
            "captura.db", f"SELECT count(*), max(secuencia) FROM {tabla}"
        )
        assert total == ultima + 1 > 200, tabla
    filas = con.consultar("captura.db", "SELECT num_paquetes, datos FROM lote_csi")
    assert all(len(decodificar(datos).paquetes) == cuantos for cuantos, datos in filas)


def test_analisis_en_vivo_y_sobre_la_sesion(crear):
    """RF-30 y RES-27: la misma señal da los mismos resultados en vivo y grabada."""
    laboratorio = crear("analisis")
    laboratorio.panel.suscribir("lab/v1/algoritmo/#")
    laboratorio.panel.suscribir("lab/v1/salud/analisis")
    modulos = [laboratorio.lanzar(m) for m in ("ingesta", "captura", "analisis")]
    simulador = laboratorio.simular(80)
    sesion = laboratorio.iniciar()
    assert simulador.wait(30) == 0
    time.sleep(0.5)
    config = temas.config_algoritmo("movimiento", "sim-lab")
    trazas = [
        TrazaAlgoritmo.model_validate_json(v)
        for v in laboratorio.panel.valores(temas.traza_algoritmo("movimiento", "sim-lab"))
    ]
    laboratorio.ordenar("detener", sesion_id=sesion)

    guardados = laboratorio.consultar(
        "captura.db",
        """SELECT r.instante, r.conclusion, r.pasos, a.nombre, a.parametros
           FROM resultado r JOIN sesion_algoritmo a ON a.id = r.algoritmo_id ORDER BY r.id""",
    )
    assert {conclusion for _, conclusion, *_ in guardados} == {"movimiento", "sin_movimiento"}
    assert {nombre for *_, nombre, _ in guardados} == {"movimiento"}
    assert all("umbral" in json.loads(parametros) for *_, parametros in guardados)
    # Todo lo guardado es exactamente lo publicado, en el mismo orden.
    publicadas = [(t.instante, t.conclusion) for t in trazas]
    grabadas = [(instante, conclusion) for instante, conclusion, *_ in guardados]
    assert publicadas[-len(grabadas) :] == grabadas

    # Al repetirlo sobre la sesión, solo faltan las primeras evaluaciones: la ventana se
    # llena de nuevo.
    filas = laboratorio.consultar(
        "captura.db", "SELECT sensor_id, recibido_en, datos FROM lote_csi ORDER BY secuencia"
    )
    resumenes, _, ilegibles = analizar(filas, Parametros())
    en_vivo = [json.loads(pasos)[4]["valor"] for _, _, pasos, *_ in guardados]
    assert ilegibles == 0 and len(resumenes) > 200
    assert list(resumenes[4:]) == en_vivo[-len(resumenes) + 4 :]
    orden = [sys.executable, "-m", "analisis.sesion", str(sesion)]
    texto = subprocess.run(
        orden, cwd=CODE, env=laboratorio.entorno, capture_output=True, text=True, check=True
    ).stdout
    assert "sim-lab" in texto and "umbral propuesto" in texto

    # El experimento no crea eventos (RES-29) y, al pararse, deja de constar como disponible.
    assert {s for (s,) in laboratorio.consultar(
        "eventos.db", "SELECT DISTINCT sensor_id FROM evento_movimiento")} == {"sim-1"}  # fmt: skip
    for modulo in reversed(modulos):
        parar(modulo)
    assert laboratorio.panel.esperar(config, "")
    assert '"caido"' in laboratorio.panel.valores(temas.salud("analisis"))[-1]


def test_un_corte_brusco_conserva_lo_recibido(crear):
    laboratorio = crear("corte")
    ingesta, captura = laboratorio.lanzar("ingesta"), laboratorio.lanzar("captura")
    simulador = laboratorio.simular(2000)
    laboratorio.iniciar()
    esperar(lambda: laboratorio.estado().csi.recibidos > 100)
    recibidos = laboratorio.estado().csi.recibidos
    captura.kill()
    captura.wait()
    (laboratorio.datos / "captura").unlink()
    captura = laboratorio.lanzar("captura")
    ((estado, fin),) = laboratorio.consultar("captura.db", "SELECT estado, fin FROM sesion")
    ((guardados, ultimo),) = laboratorio.consultar(
        "captura.db", "SELECT count(*), max(recibido_en) FROM lote_csi"
    )
    assert estado == "interrumpida" and guardados >= recibidos and fin >= ultimo
    assert esperar(lambda: laboratorio.estado().aviso)
    for proceso in (simulador, captura, ingesta):
        parar(proceso)
