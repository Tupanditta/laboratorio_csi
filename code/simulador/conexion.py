"""Conexiones MQTT del simulador: una por sensor, como las placas, y otra para la salud."""

import threading
import time

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from contratos import temas
from contratos.mensajes import EstadoModulo, SaludModulo
from simulador import VERSION
from simulador.config import Config

ESPERA_S = 5


class ErrorDeBroker(Exception):
    pass


class Conexion:
    def __init__(self, config: Config, nombre: str, tema_testamento: str, testamento: bytes):
        self._aceptada = threading.Event()
        self._motivo: mqtt.ReasonCode | None = None
        self._perdida = threading.Event()
        self._cerrando = False
        self._cliente = mqtt.Client(CallbackAPIVersion.VERSION2, client_id=nombre)
        self._cliente.username_pw_set(config.usuario, config.clave)
        self._cliente.will_set(tema_testamento, testamento, retain=True)
        self._cliente.on_connect = self._al_conectar
        self._cliente.on_disconnect = self._al_desconectar
        try:
            self._cliente.connect(config.host, config.puerto, config.keepalive_s)
        except OSError as error:
            raise ErrorDeBroker(
                f"No hay broker en {config.host}:{config.puerto} ({error.strerror or error})"
            ) from error
        self._cliente.loop_start()
        if not self._aceptada.wait(ESPERA_S):
            self.enmudecer()
            raise ErrorDeBroker("El broker no responde")
        if self._motivo is not None and self._motivo.is_failure:
            self.enmudecer()
            raise ErrorDeBroker(f"El broker rechaza la conexión: {self._motivo}")

    def _al_conectar(self, _cliente, _datos, _marcas, motivo, _propiedades) -> None:
        self._motivo = motivo
        self._aceptada.set()

    def _al_desconectar(self, *_) -> None:
        if not self._cerrando:
            self._perdida.set()

    @property
    def perdida(self) -> bool:
        return self._perdida.is_set()

    def publicar(self, tema: str, valor: bytes, retenido: bool = True) -> None:
        self._cliente.publish(tema, valor, retain=retenido)

    def cerrar(self, tema: str, ultimo_valor: bytes) -> None:
        """Cierre ordenado: publica un último valor, lo entrega y se desconecta."""
        self._cerrando = True
        ultimo = self._cliente.publish(tema, ultimo_valor, qos=1, retain=True)
        try:
            ultimo.wait_for_publish(ESPERA_S)
        except (RuntimeError, ValueError):
            pass  # La conexión ya estaba caída: el testamento hace su trabajo.
        self._cliente.disconnect()
        self._cliente.loop_stop()

    def enmudecer(self) -> None:
        """Deja de hablar sin cerrar la conexión, como en un apagón."""
        self._cerrando = True
        self._cliente.loop_stop()


def conectar_placa(config: Config, sensor_id: str) -> Conexion:
    estado = temas.de_placa(sensor_id, temas.STATUS)
    conexion = Conexion(config, sensor_id, estado, b"offline")
    conexion.publicar(estado, b"online")
    return conexion


def despedir_placa(conexion: Conexion, sensor_id: str) -> None:
    conexion.cerrar(temas.de_placa(sensor_id, temas.STATUS), b"offline")


class Salud:
    """Avisa cada 10 s de que el módulo funciona (design.md, sección 4.3)."""

    INTERVALO_S = 10

    def __init__(self, config: Config):
        self._tema = temas.salud("simulador")
        self._conexion = Conexion(
            config, "simulador", self._tema, self._mensaje(EstadoModulo.CAIDO)
        )
        self._proximo = 0.0
        self.avisar()

    @staticmethod
    def _mensaje(estado: EstadoModulo) -> bytes:
        instante = time.time_ns() // 1_000_000
        return (
            SaludModulo(estado=estado, version=VERSION, instante=instante)
            .model_dump_json()
            .encode()
        )

    @property
    def perdida(self) -> bool:
        return self._conexion.perdida

    def avisar(self) -> None:
        if time.monotonic() >= self._proximo:
            self._conexion.publicar(self._tema, self._mensaje(EstadoModulo.FUNCIONA))
            self._proximo = time.monotonic() + self.INTERVALO_S

    def cerrar(self) -> None:
        # Un valor vacío borra el retenido: parar el simulador a propósito no es una avería.
        self._conexion.cerrar(self._tema, b"")
