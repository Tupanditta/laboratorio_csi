"""Forma común de todos los algoritmos (RES-17 y RES-27)."""

from dataclasses import dataclass
from typing import Protocol

from contratos.csi import Lote
from contratos.mensajes import ConfigAlgoritmo, ValorPaso


@dataclass(frozen=True)
class Resultado:
    pasos: tuple[ValorPaso, ...]
    conclusion: str
    desde: int  # Instante en que empezó a ser cierta la conclusión


class Algoritmo(Protocol):
    """Hay uno por sensor. No usa el reloj: con los mismos datos da los mismos resultados."""

    config: ConfigAlgoritmo

    def recibir(self, lote: Lote, instante: int) -> Resultado | None:
        """Devuelve None si aún no hay datos suficientes o no toca evaluar."""
        ...
