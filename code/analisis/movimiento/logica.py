"""Algoritmo propio de movimiento (design.md, sección 8).

La idea: si nada se mueve, la forma de la señal no cambia. Se mide cuánto ha
cambiado cada subportadora en el último segundo.
"""

from dataclasses import asdict, dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from analisis.algoritmo import Resultado
from contratos.csi import Lote
from contratos.mensajes import ConfigAlgoritmo, PasoAlgoritmo, ValorPaso

VERSION = "1"  # Se cambia con cualquier modificación que altere los resultados.
VUELTA_US = 2**32  # El reloj de la placa vuelve a empezar.
SENAL_MINIMA = 0.1  # Parte de la subportadora más fuerte; por debajo no lleva señal.
MAD_A_DESVIACION = 1.4826


@dataclass(frozen=True)
class Parametros:
    umbral: float = 0.05
    ventana_ms: int = 1000
    paquetes_minimos: int = 50
    evaluar_cada_ms: int = 240  # Algo menos que un lote, para evaluar una vez en cada uno.
    hampel_paquetes: int = 7
    hampel_desviaciones: float = 3.0
    confirmar_inicio: int = 3
    confirmar_fin: int = 4


PASOS = (
    ("amplitud", "Intensidad de cada subportadora, a partir de sus partes real e imaginaria."),
    ("normalizacion", "Intensidad respecto a la media del paquete: quita los cambios de ganancia."),
    ("filtro", "Valores aislados anómalos que se han sustituido (filtro de Hampel)."),
    ("variacion", "Cuánto ha cambiado cada subportadora en la ventana, respecto a su media."),
    ("resumen", "Mediana de todas las variaciones. Es el valor que se compara con el umbral."),
    ("decision", "Evaluaciones seguidas que contradicen el estado actual; con varias, cambia."),
)


def amplitudes(lote: Lote) -> np.ndarray:
    """Una fila por paquete y una columna por subportadora."""
    partes = np.frombuffer(b"".join(p.csi for p in lote.paquetes), np.int8)
    partes = partes.reshape(len(lote.paquetes), lote.subportadoras, 2).astype(np.float64)
    return np.hypot(partes[..., 0], partes[..., 1])


def normalizar(valores: np.ndarray) -> np.ndarray:
    return valores / valores.mean(axis=1, keepdims=True)


def filtrar(valores: np.ndarray, ancho: int, desviaciones: float) -> tuple[np.ndarray, int]:
    """Filtro de Hampel a lo largo del tiempo. Devuelve también cuántos valores ha cambiado."""
    lado = ancho // 2
    vecinos = sliding_window_view(np.pad(valores, ((lado, lado), (0, 0)), "edge"), ancho, axis=0)
    centro = np.median(vecinos, axis=-1)
    dispersion = np.median(np.abs(vecinos - centro[..., None]), axis=-1) * MAD_A_DESVIACION
    # Sin dispersión no hay con qué comparar: la señal tiene pocos niveles y se repite.
    anomalos = (dispersion > 0) & (np.abs(valores - centro) > desviaciones * dispersion)
    return np.where(anomalos, centro, valores), int(anomalos.sum())


def variacion(valores: np.ndarray) -> np.ndarray:
    return valores.std(axis=0) / valores.mean(axis=0)


class Movimiento:
    def __init__(self, parametros: Parametros | None = None):
        self._p = parametros or Parametros()
        self.config = ConfigAlgoritmo(
            version=VERSION,
            parametros=asdict(self._p),
            pasos=tuple(PasoAlgoritmo(nombre=n, explicacion=e) for n, e in PASOS),
        )
        self._reiniciar()

    def _reiniciar(self) -> None:
        self._secuencia: int | None = None
        self._tiempos = np.empty(0, np.int64)
        self._amplitudes: np.ndarray | None = None
        self._evaluado_us: int | None = None
        self._hay_movimiento: bool | None = None
        self._desde = 0
        self._seguidas = 0

    def recibir(self, lote: Lote, instante: int) -> Resultado | None:
        self._acumular(lote)
        ultimo = int(self._tiempos[-1])
        if ultimo - self._tiempos[0] < 0.8 * self._p.ventana_ms * 1000:
            return None
        if len(self._tiempos) < self._p.paquetes_minimos:
            return None
        if (
            self._evaluado_us is not None
            and ultimo - self._evaluado_us < self._p.evaluar_cada_ms * 1000
        ):
            return None
        self._evaluado_us = ultimo
        return self._evaluar(instante)

    def _acumular(self, lote: Lote) -> None:
        otra_forma = (
            self._amplitudes is not None and self._amplitudes.shape[1] != lote.subportadoras
        )
        if otra_forma or (self._secuencia is not None and lote.secuencia <= self._secuencia):
            self._reiniciar()  # La placa ha vuelto a arrancar.
        self._secuencia = lote.secuencia

        tiempos = np.array([p.instante_us for p in lote.paquetes], np.int64)
        if len(self._tiempos):
            # Se cuentan las vueltas del reloj, para que el tiempo siempre avance.
            tiempos += int(self._tiempos[-1]) // VUELTA_US * VUELTA_US
            tiempos[tiempos < self._tiempos[-1] - VUELTA_US // 2] += VUELTA_US
        nuevas = amplitudes(lote)
        if self._amplitudes is not None:
            tiempos = np.concatenate((self._tiempos, tiempos))
            nuevas = np.concatenate((self._amplitudes, nuevas))
        recientes = tiempos > tiempos[-1] - self._p.ventana_ms * 1000
        self._tiempos, self._amplitudes = tiempos[recientes], nuevas[recientes]

    def _evaluar(self, instante: int) -> Resultado | None:
        assert self._amplitudes is not None
        media = self._amplitudes.mean(axis=0)
        activas = media > SENAL_MINIMA * media.max()
        con_senal = self._amplitudes[:, activas]
        con_senal = con_senal[con_senal.sum(axis=1) > 0]
        if len(con_senal) < self._p.paquetes_minimos:
            return None  # La placa envía paquetes vacíos.
        normalizada = normalizar(con_senal)
        filtrada, cambiados = filtrar(
            normalizada, self._p.hampel_paquetes, self._p.hampel_desviaciones
        )
        cambio = variacion(filtrada)
        resumen = float(np.median(cambio))
        self._decidir(resumen > self._p.umbral, instante)

        def por_subportadora(valores: np.ndarray, decimales: int) -> tuple[float | None, ...]:
            todas: list[float | None] = [None] * len(activas)
            for posicion, valor in zip(np.flatnonzero(activas), valores, strict=True):
                todas[posicion] = round(float(valor), decimales)
            return tuple(todas)

        valores = (
            por_subportadora(media[activas], 2),
            por_subportadora(normalizada.mean(axis=0), 4),
            cambiados,
            por_subportadora(cambio, 4),
            round(resumen, 5),
            self._seguidas,
        )
        return Resultado(
            pasos=tuple(
                ValorPaso(nombre=nombre, valor=valor)
                for (nombre, _), valor in zip(PASOS, valores, strict=True)
            ),
            conclusion="movimiento" if self._hay_movimiento else "sin_movimiento",
            desde=self._desde,
        )

    def _decidir(self, supera: bool, instante: int) -> None:
        if self._hay_movimiento is None:
            self._hay_movimiento, self._desde = supera, instante
        elif supera == self._hay_movimiento:
            self._seguidas = 0
        else:
            self._seguidas += 1
            necesarias = self._p.confirmar_inicio if supera else self._p.confirmar_fin
            if self._seguidas >= necesarias:
                self._hay_movimiento, self._desde, self._seguidas = supera, instante, 0
