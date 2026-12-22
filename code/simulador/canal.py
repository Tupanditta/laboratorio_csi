"""Señal Wi-Fi inventada: qué CSI recibiría una placa. Sin MQTT ni reloj.

Suma lo que rebota en paredes y muebles, que no cambia, y lo que rebota en una
persona, cuyo recorrido varía al moverse. Sirve para probar el funcionamiento,
no la calidad de los algoritmos (CU-06).
"""

import math
from cmath import exp, rect
from random import Random

from contratos.csi import Lote, Paquete

PAQUETES_POR_S = 100
SUBPORTADORAS = 64
ANCHO_HZ = 312_500  # Separación entre subportadoras
LUZ_M_S = 299_792_458
ONDA_M = LUZ_M_S / 2.437e9  # Canal 6

# Las de los bordes y la central no llevan señal. Primero van las positivas, como en la placa.
_INDICES = [k if k < SUBPORTADORAS // 2 else k - SUBPORTADORAS for k in range(SUBPORTADORAS)]
ACTIVAS = [n for n, k in enumerate(_INDICES) if 1 <= abs(k) <= 26]

NIVEL = 35  # Amplitud media de la parte fija. Cabe en un byte con signo.
RUIDO = 0.8
GANANCIA_DB = 0.4  # El receptor ajusta la ganancia en cada paquete: no es movimiento.
PROB_ANOMALIA = 0.01
REFLEJO = 0.25  # Lo que rebota en la persona, respecto a la parte fija.
RSSI = -50


def _byte(valor: float) -> int:
    return max(-127, min(127, round(valor))) & 0xFF


class Canal:
    def __init__(self, azar: Random):
        self._azar = azar
        self._fija = self._entorno()
        self._recorrido_m = azar.uniform(4, 8)
        self._velocidad_m_s = 1.0
        self._presencia = 0.0  # De 0 a 1, para que nadie aparezca ni desaparezca de golpe.

    def _entorno(self) -> list[complex]:
        rebotes = [
            (rect(self._azar.uniform(0.2, 1) / (n + 1), self._azar.uniform(0, 2 * math.pi)), n * 6)
            for n in range(5)
        ]
        suma = [
            sum(a * exp(-2j * math.pi * _INDICES[n] * ANCHO_HZ * m / LUZ_M_S) for a, m in rebotes)
            for n in ACTIVAS
        ]
        media = sum(map(abs, suma)) / len(suma)
        return [valor * NIVEL / media for valor in suma]

    def _mover(self, hay_alguien: bool) -> None:
        paso_s = 1 / PAQUETES_POR_S
        self._presencia += (hay_alguien - self._presencia) * paso_s / 0.2
        # Al andar, el recorrido del rebote se alarga o se acorta a un ritmo variable.
        self._velocidad_m_s += self._azar.gauss(0, 0.1)
        self._velocidad_m_s = max(0.4, min(2.0, self._velocidad_m_s))
        self._recorrido_m += self._velocidad_m_s * paso_s
        if self._recorrido_m > 12:
            self._recorrido_m -= 8

    def _paquete(self, instante_us: int, hay_alguien: bool) -> Paquete:
        azar = self._azar
        self._mover(hay_alguien)
        ganancia_db = azar.gauss(0, GANANCIA_DB)
        # La fase de cada paquete es arbitraria: los relojes de las antenas no coinciden.
        comun = rect(10 ** (ganancia_db / 20), azar.uniform(0, 2 * math.pi))
        reflejo = rect(NIVEL * REFLEJO * self._presencia, -2 * math.pi * self._recorrido_m / ONDA_M)
        giro = -2 * math.pi * ANCHO_HZ * self._recorrido_m / LUZ_M_S
        anomala = azar.choice(ACTIVAS) if azar.random() < PROB_ANOMALIA else None

        csi = bytearray(2 * SUBPORTADORAS)
        for n, fija in zip(ACTIVAS, self._fija, strict=True):
            valor = (fija + reflejo * rect(1, giro * _INDICES[n])) * comun
            if n == anomala:
                valor *= 2
            csi[2 * n] = _byte(valor.imag + azar.gauss(0, RUIDO))
            csi[2 * n + 1] = _byte(valor.real + azar.gauss(0, RUIDO))
        return Paquete(instante_us % 2**32, round(RSSI + ganancia_db), bytes(csi))

    def lote(self, secuencia: int, inicio_ms: int, duracion_ms: int, hay_alguien: bool) -> Lote:
        """Paquetes recibidos desde `inicio_ms`, contado desde que arrancó la placa."""
        paso_us = 1_000_000 // PAQUETES_POR_S
        paquetes = tuple(
            self._paquete(
                inicio_ms * 1000 + n * paso_us + self._azar.randrange(paso_us // 5), hay_alguien
            )
            for n in range(duracion_ms * PAQUETES_POR_S // 1000)
        )
        return Lote(secuencia, SUBPORTADORAS, paquetes)
