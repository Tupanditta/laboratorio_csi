"""El servicio de captura contra un Mosquitto real."""

import json
import sqlite3
import threading
import time
import uuid

import pytest

from captura import servicio
from captura.config import Config
from captura.servicio import Servicio
from contratos import temas
from contratos.csi import Lote, Paquete, codificar
from contratos.mensajes import EstadoCaptura, RespuestaCaptura

pytestmark = pytest.mark.integracion
SITUACION = {"nombre": "vacía", "tipo": "situacion"}


def esperar(condicion, segundos=10):
    limite = time.monotonic() + segundos
    while not (valor := condicion()):
        assert time.monotonic() < limite, "No ha ocurrido a tiempo"
        time.sleep(0.02)
    return valor


class Banco:
    """La captura en un hilo, y clientes que hacen de panel, ingesta y placa."""

    def __init__(self, broker, conectar, carpeta):
        _, _, puerto, claves = broker
        self.config = Config("127.0.0.1", puerto, claves["captura"], carpeta / "captura.db")
        self.libre = 0.5
        self.panel, self.ingesta = conectar("panel"), conectar("ingesta")
        self.placa = conectar("simulador")
        self.sensor = f"s-{uuid.uuid4().hex[:8]}"  # Sin restos de otras pruebas en el broker.
        self.panel.suscribir("lab/v1/#")
        self.conectar_sensor()
        self.hilo = None

    def arrancar(self):
        self.parar_ya = threading.Event()

        def ejecutar():  # La base solo se puede usar desde el hilo que la abre.
            Servicio(self.config, lambda _: self.libre).ejecutar(self.parar_ya)

        self.hilo = threading.Thread(target=ejecutar)
        self.panel.recibidos.clear()
        self.hilo.start()
        assert self.panel.esperar(temas.CAPTURA_ESTADO)
        time.sleep(0.2)  # Da tiempo a recibir los estados retenidos de los sensores.

    def parar(self):
        if self.hilo is not None:
            self.parar_ya.set()
            self.hilo.join(10)
            assert not self.hilo.is_alive()
            self.hilo = None

    def _publicar(self, cliente, tema, datos, retenido=False):
        valor = datos if isinstance(datos, bytes) else json.dumps(datos)
        cliente.mqtt.publish(tema, valor, qos=1, retain=retenido).wait_for_publish(5)

    def conectar_sensor(self, conectado=True):
        estado = {"conectado": conectado, "calibrando": False, "movimiento": None, "instante": 1}
        self._publicar(self.ingesta, temas.estado_sensor(self.sensor), estado, True)

    def lecturas(self, *secuencias):
        for n in secuencias:
            datos = {"secuencia": n, "instante": time.time_ns() // 10**6,
                     "puntuacion": 0.5, "umbral": 0.5, "movimiento": True}  # fmt: skip
            self._publicar(self.ingesta, temas.lectura_sensor(self.sensor), datos)

    def ordenar(self, accion, orden_id=None, retenido=False, **datos):
        orden_id = orden_id or str(uuid.uuid4())
        anteriores = len(self.panel.valores(temas.CAPTURA_RESPUESTA))
        self._publicar(
            self.panel,
            temas.CAPTURA_ORDEN,
            {"accion": accion, "orden_id": orden_id} | datos,
            retenido,
        )
        valores = esperar(lambda: self.panel.valores(temas.CAPTURA_RESPUESTA)[anteriores:])
        respuesta = RespuestaCaptura.model_validate_json(valores[0])
        assert str(respuesta.orden_id) == orden_id
        return respuesta

    def iniciar(self, etiquetas=(SITUACION,), sensores=None, **opciones):
        sensores = [
            {"sensor_id": s, "habitacion": "Salón", "antena": "integrada", "modo": "router"}
            for s in sensores or [self.sensor]
        ]
        return self.ordenar(
            "iniciar", nombre="Prueba", etiquetas=etiquetas, sensores=sensores, **opciones
        )

    def estado(self):
        return EstadoCaptura.model_validate_json(self.panel.valores(temas.CAPTURA_ESTADO)[-1])

    def consultar(self, sql):
        db = sqlite3.connect(self.config.base, timeout=5)
        try:
            return db.execute(sql).fetchall()
        finally:
            db.close()


@pytest.fixture
def banco(broker, conectar, tmp_path):
    banco = Banco(broker, conectar, tmp_path)
    yield banco
    banco.parar()


def test_grabar_de_principio_a_fin(banco):
    banco.arrancar()
    banco.lecturas(1, 2)  # Antes de empezar: no se guardan.
    sesion = banco.iniciar()
    assert sesion.correcta
    banco.lecturas(3, 4, 7)
    esperar(lambda: banco.estado().lecturas.recibidos == 3)
    assert banco.estado().lecturas.perdidos == 2
    assert banco.estado().sesion_id == sesion.sesion_id
    assert banco.ordenar("detener", sesion_id=sesion.sesion_id).correcta
    banco.lecturas(8)
    esperar(lambda: banco.estado().sesion_id is None)
    assert banco.consultar("SELECT estado, fin >= inicio FROM sesion") == [("completa", 1)]
    assert banco.consultar("SELECT secuencia FROM lectura") == [(0,), (1,), (4,)]


def test_reparte_el_csi_se_grabe_o_no(banco):
    banco.arrancar()
    lote = codificar(Lote(0, 1, (Paquete(0, -50, b"ab"),)))
    bruto = temas.de_placa("sim-lab", temas.CSI_BRUTO)
    banco._publicar(banco.placa, bruto, b"\x00roto")
    banco._publicar(banco.placa, bruto, lote)
    assert banco.panel.esperar(temas.csi_sensor("sim-lab"))
    recibidos = [v for t, v, _ in banco.panel.recibidos if t == temas.csi_sensor("sim-lab")]
    assert recibidos == [lote]


def test_ordenes_rechazadas(banco):
    banco.arrancar()
    configuracion = {"nombre": "antena", "tipo": "configuracion"}
    assert "situación" in banco.iniciar(etiquetas=[configuracion]).error
    assert "conectado" in banco.iniciar(sensores=["s-otro"]).error
    banco.libre = 0.05
    assert "disco" in banco.iniciar().error
    banco.libre = 0.5
    assert banco.consultar("SELECT count(*) FROM sesion") == [(0,)]

    sesion = banco.iniciar().sesion_id
    assert "Ya se está grabando" in banco.iniciar().error
    assert "no se está grabando" in banco.ordenar("detener", sesion_id=99).error
    assert "eliminar" in banco.ordenar("eliminar", sesion_id=sesion).error
    assert "no existe" in banco.ordenar("eliminar", sesion_id=99).error


def test_un_sensor_desconectado_no_basta_para_empezar(banco):
    banco.conectar_sensor(False)
    banco.arrancar()
    assert "conectado" in banco.iniciar().error


def test_corregir_y_eliminar(banco):
    banco.arrancar()
    sesion = banco.iniciar().sesion_id
    banco.ordenar("detener", sesion_id=sesion)
    cambios = {"nombre": "Otro", "notas": None, "etiquetas": [SITUACION]}
    assert banco.ordenar("corregir", sesion_id=sesion, **cambios).correcta
    assert banco.consultar("SELECT nombre FROM sesion") == [("Otro",)]
    sin_etiqueta = cambios | {"etiquetas": []}
    assert not banco.ordenar("corregir", sesion_id=sesion, **sin_etiqueta).correcta
    assert banco.ordenar("eliminar", sesion_id=sesion).correcta
    assert banco.consultar("SELECT count(*) FROM sesion") == [(0,)]


def test_carpetas(banco):
    banco.arrancar()
    salon = banco.ordenar("crear_carpeta", nombre="  Salón ").carpeta_id
    assert "Ya existe" in banco.ordenar("crear_carpeta", nombre="salón").error
    assert "en blanco" in banco.ordenar("crear_carpeta", nombre="  ").error
    assert "carpeta" in banco.iniciar(carpetas=[99]).error
    sesion = banco.iniciar(carpetas=[salon]).sesion_id
    assert banco.consultar("SELECT * FROM sesion_carpeta") == [(salon, sesion)]
    # Se puede organizar también mientras se graba.
    assert banco.ordenar("organizar", sesiones=[sesion], quitar=[salon]).correcta
    assert banco.consultar("SELECT * FROM sesion_carpeta") == []
    renombrada = banco.ordenar("renombrar_carpeta", carpeta_id=salon, nombre="Pasillo")
    assert renombrada.carpeta_id == salon
    assert banco.consultar("SELECT nombre FROM carpeta") == [("Pasillo",)]
    assert banco.ordenar("eliminar_carpeta", carpeta_id=salon).correcta
    assert not banco.ordenar("eliminar_carpeta", carpeta_id=salon).correcta


def test_repetir_una_orden_no_repite_la_accion(banco):
    banco.arrancar()
    orden_id = str(uuid.uuid4())
    primera, segunda = banco.iniciar(orden_id=orden_id), banco.iniciar(orden_id=orden_id)
    assert primera == segunda and primera.correcta
    assert banco.consultar("SELECT count(*) FROM sesion") == [(1,)]


def test_una_orden_retenida_no_se_ejecuta_al_arrancar(banco):
    datos = {"accion": "eliminar", "orden_id": str(uuid.uuid4()), "sesion_id": 1}
    banco._publicar(banco.panel, temas.CAPTURA_ORDEN, datos, retenido=True)
    try:
        banco.arrancar()
        time.sleep(0.3)
        assert banco.panel.valores(temas.CAPTURA_RESPUESTA) == []
    finally:
        banco._publicar(banco.panel, temas.CAPTURA_ORDEN, b"", retenido=True)


def test_parar_el_servicio_conserva_lo_recibido(banco):
    banco.arrancar()
    banco.iniciar()
    banco.lecturas(0, 1)
    esperar(lambda: banco.estado().lecturas.recibidos == 2)
    banco.parar()
    assert banco.consultar("SELECT estado FROM sesion") == [("interrumpida",)]
    assert banco.consultar("SELECT count(*) FROM lectura") == [(2,)]
    banco.arrancar()
    assert banco.estado().sesion_id is None


def test_poco_espacio_interrumpe_la_sesion(banco, monkeypatch):
    monkeypatch.setattr(servicio, "ESPACIO_S", 0.2)
    banco.arrancar()
    banco.iniciar()
    banco.libre = 0.05
    aviso = esperar(lambda: banco.estado().aviso)
    assert "«Prueba»" in aviso and "disco" in aviso
    assert banco.estado().sesion_id is None
    assert banco.consultar("SELECT estado FROM sesion") == [("interrumpida",)]


@pytest.mark.parametrize("vuelve", [True, False])
def test_base_bloqueada(banco, monkeypatch, vuelve):
    """Si vuelve a tiempo no se pierde nada; si no, la sesión consta como interrumpida."""
    monkeypatch.setattr(servicio, "SIN_GUARDAR_S", 60 if vuelve else 0.5)
    banco.arrancar()
    banco.iniciar()
    bloqueo = sqlite3.connect(banco.config.base, isolation_level=None)
    bloqueo.execute("BEGIN IMMEDIATE")
    banco.lecturas(*range(5))
    if vuelve:
        time.sleep(2.5)
    else:
        esperar(lambda: banco.estado().aviso)
    bloqueo.execute("ROLLBACK")
    bloqueo.close()
    if vuelve:
        esperar(lambda: banco.consultar("SELECT count(*) FROM lectura") == [(5,)])
        assert banco.estado().sesion_id is not None
    else:
        esperar(lambda: banco.consultar("SELECT estado FROM sesion") == [("interrumpida",)])
        assert banco.iniciar().correcta  # Se puede volver a grabar.
