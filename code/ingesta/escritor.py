"""Hilo que guarda los cambios. Si la base no responde, los conserva y reintenta (RNF-07)."""

import logging
import sqlite3
import threading
import time
from collections.abc import Callable

from ingesta.datos import Almacen
from ingesta.logica import Cambio, EstadoCambiado, EventoActualizado, Lectura, UmbralCambiado

registro = logging.getLogger("ingesta.escritor")
REINTENTO_S = 0.5
LIMPIEZA_S = 24 * 3600
DIA_MS = 24 * 3600 * 1000


def compactar(cambios: list[Cambio]) -> list[Cambio]:
    """Deja solo el último estado y la última puntuación de cada evento.

    Así la espera por una base bloqueada casi no ocupa memoria, y nunca se
    descarta un inicio, un cierre ni una incidencia.
    """
    vistos, resultado = set(), []
    for cambio in reversed(cambios):
        match cambio:
            case EstadoCambiado(sensor_id=clave) | EventoActualizado(evento_id=clave):
                if (type(cambio), clave) in vistos:
                    continue
                vistos.add((type(cambio), clave))
        resultado.append(cambio)
    resultado.reverse()
    return resultado


class Escritor(threading.Thread):
    def __init__(self, almacen: Almacen, conservacion_dias: int, hora: Callable[[], int]):
        super().__init__(name="escritor", daemon=True)
        self._almacen = almacen
        self._conservacion_ms = conservacion_dias * DIA_MS
        self._hora = hora
        self._pendientes: list[Cambio] = []
        self._aviso = threading.Condition()
        self._parar = False

    def guardar(self, cambios: list[Cambio]) -> None:
        nuevos = [cambio for cambio in cambios if not isinstance(cambio, Lectura | UmbralCambiado)]
        if nuevos:
            with self._aviso:
                self._pendientes = compactar(self._pendientes + nuevos)
                self._aviso.notify()

    def terminar(self, espera_s: float) -> bool:
        """Guarda lo pendiente y para. Devuelve si le ha dado tiempo."""
        with self._aviso:
            self._parar = True
            self._aviso.notify()
        self.join(espera_s)
        return not self.is_alive()

    def run(self) -> None:
        limpiar_en = time.monotonic()
        fallando = False
        while True:
            with self._aviso:
                if not self._pendientes and not self._parar:
                    self._aviso.wait(max(0, limpiar_en - time.monotonic()))
                lote, self._pendientes = self._pendientes, []
                if not lote and self._parar:
                    return
            try:
                if lote:
                    self._guardar_lote(lote)
                    lote = []
                if time.monotonic() >= limpiar_en and not self._parar:
                    # Por lotes: entre uno y otro se atiende lo que haya llegado.
                    terminado = not self._almacen.borrar_anteriores(
                        self._hora() - self._conservacion_ms
                    )
                    limpiar_en = time.monotonic() + (LIMPIEZA_S if terminado else 0)
                if fallando:
                    registro.info("La base vuelve a admitir escrituras")
                    fallando = False
            except sqlite3.Error as error:
                if not fallando:
                    registro.error("No se puede escribir en la base, se reintenta: %s", error)
                    fallando = True
                with self._aviso:
                    self._pendientes = compactar(lote + self._pendientes)
                time.sleep(REINTENTO_S)

    def _guardar_lote(self, lote: list[Cambio]) -> None:
        try:
            self._almacen.aplicar(lote)
        except sqlite3.IntegrityError:
            # Un cambio incoherente no debe bloquear al resto: se guardan de uno en uno.
            for posicion, cambio in enumerate(lote):
                try:
                    self._almacen.aplicar([cambio])
                except sqlite3.IntegrityError as error:
                    registro.error("Cambio descartado (%s): %r", error, cambio)
                except sqlite3.Error:
                    # Lo ya guardado no se repite.
                    del lote[:posicion]
                    raise
