"""El panel avisa de que está en marcha, como los demás módulos (design.md, sección 4.3)."""

import threading
import time

from contratos import temas
from contratos.mensajes import EstadoModulo, SaludModulo
from panel import VERSION
from panel.comun.mqtt import Conexion

PUBLICAR_S = 10
REVISAR_S = 0.5


def mensaje(estado: EstadoModulo) -> str:
    instante = time.time_ns() // 1_000_000
    return SaludModulo(estado=estado, version=VERSION, instante=instante).model_dump_json()


class Latido:
    def __init__(self, conexion: Conexion):
        self._conexion = conexion
        self._parar = threading.Event()
        self._hilo = threading.Thread(target=self._latir, name="latido", daemon=True)

    def arrancar(self) -> None:
        self._hilo.start()

    def parar(self) -> None:
        self._parar.set()
        self._hilo.join()
        self._publicar(EstadoModulo.CAIDO)

    def _publicar(self, estado: EstadoModulo) -> bool:
        return self._conexion.publicar(temas.salud("panel"), mensaje(estado), retenido=True)

    def _latir(self) -> None:
        siguiente = 0.0
        while not self._parar.wait(REVISAR_S):
            if not self._conexion.conectada:
                siguiente = 0.0  # Al volver se publica enseguida.
            elif time.monotonic() >= siguiente and self._publicar(EstadoModulo.FUNCIONA):
                siguiente = time.monotonic() + PUBLICAR_S
