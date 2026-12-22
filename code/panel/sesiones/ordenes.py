"""Órdenes a `captura` por MQTT, y lo que esta cuenta de sí misma (design.md, sección 4.3)."""

import threading
import time
from collections.abc import Callable
from concurrent.futures import Future
from typing import Protocol
from uuid import UUID

from contratos import temas
from contratos.mensajes import (
    EstadoCaptura,
    EstadoModulo,
    OrdenCaptura,
    RespuestaCaptura,
    SaludModulo,
)

SUSCRIPCIONES = [
    (temas.CAPTURA_RESPUESTA, 1),
    (temas.CAPTURA_ESTADO, 1),
    (temas.salud("captura"), 1),
]
ESPERA_S = 5
SALUD_CADUCA_MS = 30_000


class GrabacionNoDisponible(Exception):
    """`captura` no responde."""


class OrdenRechazada(Exception):
    """`captura` no acepta la orden. El mensaje explica por qué."""


class _Conexion(Protocol):
    @property
    def conectada(self) -> bool: ...

    def publicar(self, tema: str, valor: str) -> bool: ...


def _ahora() -> int:
    return time.time_ns() // 1_000_000


class Grabadora:
    conexion: _Conexion

    def __init__(self, hora: Callable[[], int] = _ahora, espera_s: float = ESPERA_S):
        self._hora = hora
        self._espera_s = espera_s
        self._esperando: dict[UUID, Future[RespuestaCaptura]] = {}
        self._cerrojo = threading.Lock()
        self._salud: SaludModulo | None = None
        self._estado: EstadoCaptura | None = None

    def recibir(self, tema: str, valor: bytes, _retenido: bool) -> None:
        if tema == temas.CAPTURA_ESTADO:
            self._estado = EstadoCaptura.model_validate_json(valor)
        elif tema == temas.CAPTURA_RESPUESTA:
            respuesta = RespuestaCaptura.model_validate_json(valor)
            with self._cerrojo:
                futuro = self._esperando.pop(respuesta.orden_id, None)
            if futuro is not None:  # Puede ser la respuesta a otra ventana del panel.
                futuro.set_result(respuesta)
        else:
            self._salud = SaludModulo.model_validate_json(valor)

    @property
    def disponible(self) -> bool:
        salud = self._salud
        return (
            self.conexion.conectada
            and salud is not None
            and salud.estado is EstadoModulo.FUNCIONA
            and self._hora() - salud.instante < SALUD_CADUCA_MS
        )

    @property
    def estado(self) -> EstadoCaptura | None:
        """None si no se sabe: lo último que dijo ya no es de fiar."""
        return self._estado if self.disponible else None

    def ordenar(self, orden: OrdenCaptura) -> int:
        """Envía la orden, espera la respuesta y devuelve el número de la sesión."""
        futuro: Future[RespuestaCaptura] = Future()
        with self._cerrojo:
            self._esperando[orden.orden_id] = futuro
        try:
            if not self.conexion.publicar(temas.CAPTURA_ORDEN, orden.model_dump_json()):
                raise GrabacionNoDisponible
            respuesta = futuro.result(self._espera_s)
        except TimeoutError:
            raise GrabacionNoDisponible from None
        finally:
            with self._cerrojo:
                self._esperando.pop(orden.orden_id, None)
        if not respuesta.correcta or respuesta.sesion_id is None:
            raise OrdenRechazada(respuesta.error or "No se ha podido cumplir la orden")
        return respuesta.sesion_id
