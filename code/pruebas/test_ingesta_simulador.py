"""Recorrido completo: simulador → broker → ingesta → eventos.db."""

import os
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from contratos import temas
from contratos.mensajes import EstadoSensor, EventoMovimiento, SaludModulo

pytestmark = pytest.mark.integracion
CODE = Path(__file__).resolve().parents[1]
VELOCIDAD = 20


class Laboratorio:
    def __init__(self, broker, datos):
        _, _, puerto, claves = broker
        self.base = datos / "eventos.db"
        self.registro = datos / "registro"
        self.entorno = os.environ | {
            "LAB_MQTT_HOST": "127.0.0.1",
            "LAB_MQTT_PUERTO": str(puerto),
            "LAB_MQTT_CLAVE_SIMULADOR": claves["simulador"],
            "LAB_MQTT_CLAVE_INGESTA": claves["ingesta"],
            "LAB_DIR_DATOS": str(datos),
        }
        self.procesos = []

    def _lanzar(self, *orden):
        with self.registro.open("a") as salida:
            proceso = subprocess.Popen(
                [sys.executable, "-m", *orden], cwd=CODE, env=self.entorno,
                stdout=salida, stderr=salida,
            )  # fmt: skip
        self.procesos.append(proceso)
        return proceso

    def ingesta(self):
        conexiones = (
            self.registro.read_text().count("Conectado al broker")
            if (self.registro.exists())
            else 0
        )
        proceso = self._lanzar("ingesta")
        esperar(lambda: self.registro.read_text().count("Conectado al broker") > conexiones)
        return proceso

    def simular(self, escenario, segundos, sensores=1, *opciones):
        return self._lanzar(
            "simulador", escenario, "--sensores", str(sensores), "--duracion", str(segundos),
            "--velocidad", str(VELOCIDAD), *opciones,
        )  # fmt: skip

    def consultar(self, sql):
        db = sqlite3.connect(self.base, timeout=5)
        try:
            return db.execute(sql).fetchall()
        finally:
            db.close()

    def desconectados(self):
        """Puede incluir sensores de otras pruebas: el broker conserva su último estado."""
        filas = self.consultar("SELECT sensor_id FROM estado_sensor WHERE conectado = 0")
        return {sensor for (sensor,) in filas}

    def eventos(self):
        return self.consultar(
            "SELECT id, sensor_id, fin, motivo_cierre, inicio_estimado FROM evento_movimiento"
            " ORDER BY inicio, sensor_id"
        )


def esperar(condicion, segundos=10):
    limite = time.monotonic() + segundos
    while not condicion():
        assert time.monotonic() < limite, "No ha ocurrido a tiempo"
        time.sleep(0.05)


@pytest.fixture
def laboratorio(broker, tmp_path):
    laboratorio = Laboratorio(broker, tmp_path)
    yield laboratorio
    for proceso in laboratorio.procesos:
        proceso.kill()
        proceso.wait()


@pytest.fixture
def oyente(conectar):
    """Ve lo que publica el simulador, para compararlo con lo guardado."""
    cliente = conectar("ingesta")
    cliente.suscribir(f"{temas.SENSORES}/#")
    time.sleep(0.2)
    cliente.recibidos.clear()
    return cliente


def movimientos(oyente, sensor):
    return oyente.valores(temas.de_placa(sensor, temas.MOTION))


def parar(proceso):
    proceso.send_signal(signal.SIGTERM)
    assert proceso.wait(15) == 0


def test_cada_movimiento_simulado_es_un_evento(laboratorio, oyente, conectar):
    panel = conectar("panel")
    panel.suscribir("lab/v1/#")
    ingesta = laboratorio.ingesta()
    assert laboratorio.simular("movimiento", 120, sensores=2).wait(30) == 0
    esperar(lambda: laboratorio.desconectados() >= {"sim-1", "sim-2"})
    parar(ingesta)

    eventos = laboratorio.eventos()
    for sensor in ("sim-1", "sim-2"):
        del_sensor = [e for e in eventos if e[1] == sensor]
        assert len(del_sensor) == movimientos(oyente, sensor).count("ON") > 2
        assert all(fin is not None for _, _, fin, _, _ in del_sensor)
        cerrados = [m for *_, m, _ in del_sensor].count("normal")
        assert cerrados >= len(del_sensor) - 1  # El último puede cortarse al terminar.

        publicados = panel.valores(temas.evento_sensor(sensor))
        avisos = [EventoMovimiento.model_validate_json(v) for v in publicados]
        assert {str(a.evento_id) for a in avisos if a.tipo == "fin"} == {e[0] for e in del_sensor}
        ultimo = EstadoSensor.model_validate_json(panel.valores(temas.estado_sensor(sensor))[-1])
        assert (ultimo.conectado, ultimo.movimiento) == (False, None)
        assert len(panel.valores(temas.lectura_sensor(sensor))) == 440
    salud = [SaludModulo.model_validate_json(v) for v in panel.valores(temas.salud("ingesta"))]
    assert salud[-1].estado == "caido"
    assert "funciona" in {s.estado for s in salud}


def test_los_mensajes_invalidos_no_crean_eventos(laboratorio, oyente):
    ingesta = laboratorio.ingesta()
    assert laboratorio.simular("invalidos", 100).wait(30) == 0
    esperar(lambda: laboratorio.desconectados() >= {"sim-1"})
    parar(ingesta)
    assert len(laboratorio.eventos()) == movimientos(oyente, "sim-1").count("ON") > 1
    assert "mensajes descartados" in laboratorio.registro.read_text()


def test_el_csi_no_cambia_los_eventos(laboratorio, oyente):
    """La ingesta sabe si la placa de laboratorio está conectada, pero no toca su CSI."""
    ingesta = laboratorio.ingesta()
    assert laboratorio.simular("movimiento", 60, 1, "--laboratorio").wait(30) == 0
    esperar(lambda: laboratorio.desconectados() >= {"sim-1", "sim-lab"})
    parar(ingesta)
    eventos = laboratorio.eventos()
    assert {e[1] for e in eventos} == {"sim-1"}
    assert len(eventos) == movimientos(oyente, "sim-1").count("ON") > 0
    assert "descartados" not in laboratorio.registro.read_text()


def test_tras_un_corte_brusco_continua_el_mismo_evento(laboratorio, oyente):
    ingesta = laboratorio.ingesta()
    simulador = laboratorio.simular("movimiento", 2000)
    esperar(lambda: any(fin is None for _, _, fin, _, _ in laboratorio.eventos()), 20)
    ingesta.kill()
    ingesta.wait()
    simulador.send_signal(signal.SIGSTOP)  # Para que el movimiento no acabe entretanto.
    (abierto,) = [e[0] for e in laboratorio.eventos() if e[2] is None]
    seguia = movimientos(oyente, "sim-1")[-1] == "ON"

    ingesta = laboratorio.ingesta()
    time.sleep(1)  # Da tiempo a aplicar los valores retenidos.
    simulador.send_signal(signal.SIGCONT)
    esperar(lambda: all(e[2] for e in laboratorio.eventos() if e[0] == abierto), 20)
    (evento,) = [e for e in laboratorio.eventos() if e[0] == abierto]
    assert evento[3] == ("normal" if seguia else "recuperacion")
    parar(simulador)
    parar(ingesta)


def test_base_bloqueada_mientras_llegan_movimientos(laboratorio, oyente):
    """Más tiempo que la espera de SQLite (5 s), para probar también los reintentos."""
    ingesta = laboratorio.ingesta()
    bloqueo = sqlite3.connect(laboratorio.base, isolation_level=None)
    bloqueo.execute("BEGIN IMMEDIATE")
    assert laboratorio.simular("movimiento", 130).wait(30) == 0
    assert laboratorio.eventos() == []
    bloqueo.execute("ROLLBACK")
    bloqueo.close()
    esperado = movimientos(oyente, "sim-1").count("ON")
    esperar(lambda: len(laboratorio.eventos()) == esperado > 2)
    assert all(e[2] for e in laboratorio.eventos())
    parar(ingesta)


def test_el_tiempo_parada_consta_como_un_corte(laboratorio):
    """Si no, el histórico lo enseñaría como un rato sin movimiento (CU-04)."""
    ingesta = laboratorio.ingesta()
    simulador = laboratorio.simular("tranquila", 2000)
    estado = "SELECT actualizado_en FROM estado_sensor WHERE sensor_id = 'sim-1' AND movimiento = 0"
    esperar(lambda: laboratorio.consultar(estado))
    ingesta.kill()
    ingesta.wait()
    ((parada,),) = laboratorio.consultar(estado)
    time.sleep(10)
    vuelta = time.time() * 1000
    ingesta = laboratorio.ingesta()
    incidencias = (
        "SELECT tipo, instante FROM evento_sensor WHERE sensor_id = 'sim-1' ORDER BY id DESC"
    )
    esperar(lambda: laboratorio.consultar(incidencias)[0][1] > vuelta)
    conectado, desconectado = laboratorio.consultar(incidencias)[:2]
    assert conectado[0] == "conectado"
    assert desconectado == ("desconectado", parada)
    parar(simulador)
    parar(ingesta)
