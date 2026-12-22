"""Conexión de una sección con el broker. Si el broker falla, solo le afecta a ella."""

import logging
import threading
from collections.abc import Callable, Sequence

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from panel.config import Mqtt

registro = logging.getLogger("panel")


class Conexion:
    """`al_recibir` se llama desde otro hilo con el tema, el contenido y si estaba retenido."""

    def __init__(
        self,
        ajustes: Mqtt,
        seccion: str,
        suscripciones: Sequence[tuple[str, int]],
        al_recibir: Callable[[str, bytes, bool], None],
    ):
        self._seccion = seccion
        self._suscripciones = list(suscripciones)
        self._recibir = al_recibir
        self._conectada = threading.Event()
        self._fallos: set[str] = set()
        self._cliente = mqtt.Client(CallbackAPIVersion.VERSION2, client_id=f"panel-{seccion}")
        self._cliente.username_pw_set(ajustes.usuario, ajustes.clave)
        self._cliente.reconnect_delay_set(1, 10)
        self._cliente.on_connect = self._al_conectar
        self._cliente.on_disconnect = self._al_desconectar
        self._cliente.on_message = self._al_recibir
        self._cliente.connect_async(ajustes.host, ajustes.puerto, keepalive=15)

    @property
    def conectada(self) -> bool:
        return self._conectada.is_set()

    def arrancar(self) -> None:
        self._cliente.loop_start()

    def parar(self) -> None:
        self._cliente.disconnect()
        self._cliente.loop_stop()

    def publicar(self, tema: str, valor: str) -> bool:
        """Falso si no hay broker: no se deja para después."""
        return self.conectada and self._cliente.publish(tema, valor, qos=1).rc == 0

    def _al_conectar(self, cliente, _datos, _marcas, motivo, _propiedades) -> None:
        if motivo.is_failure:
            registro.error("El broker rechaza a la sección %s: %s", self._seccion, motivo)
            return
        cliente.subscribe(self._suscripciones)
        self._conectada.set()

    def _al_desconectar(self, *_) -> None:
        if self.conectada:
            self._conectada.clear()
            registro.warning("La sección %s ha perdido el broker, se reintenta", self._seccion)

    def _al_recibir(self, _cliente, _datos, mensaje) -> None:
        try:
            self._recibir(mensaje.topic, mensaje.payload, mensaje.retain)
        except Exception as error:
            # Un mensaje que no se entiende no debe detener a los demás. Se avisa una vez
            # por tema, para no llenar el registro.
            if mensaje.topic not in self._fallos and len(self._fallos) < 100:
                self._fallos.add(mensaje.topic)
                registro.warning(
                    "Mensaje descartado en %.100s: %s", mensaje.topic, type(error).__name__
                )
