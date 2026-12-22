"""Une las piezas: MQTT → lógica → base de datos y mensajes internos."""

import logging
import queue
import threading
import time
from collections.abc import Callable
from enum import Enum, auto

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from contratos.mensajes import EstadoModulo
from ingesta import salida
from ingesta.config import Config
from ingesta.datos import Almacen
from ingesta.entrada import SUSCRIPCIONES, MensajeInvalido, interpretar
from ingesta.escritor import Escritor
from ingesta.logica import Cambio, Dato, Ingesta

registro = logging.getLogger("ingesta")
REVISION_S = 0.25
SALUD_S = 10
CIERRE_S = 10


class _Broker(Enum):
    CONECTADO = auto()
    PERDIDO = auto()


class Reloj:
    """Hora del servidor en milisegundos UTC. Nunca retrocede."""

    def __init__(self):
        self._ultima = 0
        self._cerrojo = threading.Lock()

    def __call__(self) -> int:
        with self._cerrojo:
            self._ultima = max(self._ultima, time.time_ns() // 1_000_000)
            return self._ultima


class Servicio:
    def __init__(self, config: Config):
        self._hora = Reloj()
        self._almacen = Almacen(config.base)
        self._logica = Ingesta(self._almacen.cargar(), self._hora())
        self._escritor = Escritor(self._almacen, config.conservacion_dias, self._hora)
        # Todo pasa por una cola, para que la lógica trabaje siempre en un solo hilo.
        self._cola: queue.SimpleQueue[tuple[_Broker | Dato, bool, int]] = queue.SimpleQueue()
        self._conectado = False
        self._invalidos, self._avisado_en = 0, float("-inf")

        self._cliente = mqtt.Client(CallbackAPIVersion.VERSION2, client_id="ingesta")
        self._cliente.username_pw_set(config.usuario, config.clave)
        caido = salida.salud(EstadoModulo.CAIDO, self._hora())
        self._cliente.will_set(caido.tema, caido.mensaje.model_dump_json(), caido.qos, True)
        self._cliente.reconnect_delay_set(1, 10)
        self._cliente.on_connect = self._al_conectar
        self._cliente.on_disconnect = self._al_desconectar
        self._cliente.on_message = self._al_recibir
        self._cliente.connect_async(config.host, config.puerto, keepalive=15)

    # --- Hilo de MQTT: solo valida, pone la hora y encola ---

    def _al_conectar(self, cliente, _datos, _marcas, motivo, _propiedades) -> None:
        if motivo.is_failure:
            registro.error("El broker rechaza la conexión: %s", motivo)
            return
        registro.info("Conectado al broker")
        self._conectado = True
        self._cola.put((_Broker.CONECTADO, False, self._hora()))
        cliente.subscribe([(tema, 1) for tema in SUSCRIPCIONES])

    def _al_desconectar(self, *_) -> None:
        if self._conectado:
            self._conectado = False
            registro.warning("Se ha perdido el broker, se reintenta")
            self._cola.put((_Broker.PERDIDO, False, self._hora()))

    def _al_recibir(self, _cliente, _datos, mensaje) -> None:
        try:
            dato = interpretar(mensaje.topic, mensaje.payload)
        except MensajeInvalido as error:
            self._avisar_invalido(mensaje, error)
        else:
            self._cola.put((dato, mensaje.retain, self._hora()))

    def _avisar_invalido(self, mensaje, error: MensajeInvalido) -> None:
        """Como mucho una línea por segundo, para que una placa averiada no llene el registro."""
        self._invalidos += 1
        if time.monotonic() - self._avisado_en >= 1:
            registro.warning(
                "%d mensajes descartados; el último, en %.100s: %s (%.40r)",
                self._invalidos,
                mensaje.topic,
                error,
                mensaje.payload,
            )
            self._invalidos, self._avisado_en = 0, time.monotonic()

    # --- Hilo principal ---

    def ejecutar(self, parar: threading.Event) -> None:
        self._escritor.start()
        self._cliente.loop_start()
        proxima_salud = proxima_revision = time.monotonic()
        try:
            while not parar.is_set():
                self._atender(proxima_revision)
                ahora = time.monotonic()
                if ahora >= proxima_revision:
                    self._difundir(self._logica.revisar(self._hora()))
                    proxima_revision = ahora + REVISION_S
                if ahora >= proxima_salud and self._conectado:
                    self._publicar(salida.salud(EstadoModulo.FUNCIONA, self._hora()))
                    proxima_salud = ahora + SALUD_S
                if not self._escritor.is_alive():
                    raise RuntimeError("El hilo que guarda los datos se ha detenido")
        finally:
            self._cerrar()

    def _atender(self, hasta: float) -> None:
        try:
            entrada, retenido, instante = self._cola.get(timeout=max(0, hasta - time.monotonic()))
        except queue.Empty:
            return
        match entrada:
            case _Broker.CONECTADO:
                self._logica.broker_conectado(instante)
            case _Broker.PERDIDO:
                self._difundir(self._logica.broker_perdido(instante))
            case _:
                self._difundir(self._logica.recibir(entrada, retenido, instante))

    def _difundir(self, cambios: list[Cambio]) -> None:
        self._escritor.guardar(cambios)
        for cambio in cambios:
            if (publicacion := salida.publicacion(cambio)) is not None:
                self._publicar(publicacion)

    def _publicar(self, publicacion: salida.Publicacion) -> mqtt.MQTTMessageInfo:
        tema, mensaje, qos, retenido = publicacion
        return self._cliente.publish(tema, mensaje.model_dump_json(), qos, retenido)

    def _cerrar(self) -> None:
        """Los eventos en curso se dejan abiertos: al volver se continúan o se cierran."""
        if self._conectado:
            ultimo = self._publicar(salida.salud(EstadoModulo.CAIDO, self._hora()))
            _sin_error(lambda: ultimo.wait_for_publish(2))
        self._conectado = False
        self._cliente.disconnect()
        self._cliente.loop_stop()
        if self._escritor.terminar(CIERRE_S):
            self._almacen.cerrar()
        else:
            registro.error("Se cierra con cambios sin guardar")


def _sin_error(accion: Callable[[], object]) -> None:
    try:
        accion()
    except (RuntimeError, ValueError):
        pass  # El broker se ha ido mientras se cerraba.
