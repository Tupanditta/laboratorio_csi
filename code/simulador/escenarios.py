"""Qué hace cada sensor simulado y en qué momento. Sin MQTT ni reloj.

Un escenario es una secuencia sin fin de acciones ordenadas por tiempo. Con la
misma semilla y el mismo sensor, la secuencia es siempre la misma (RNF-27).
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from enum import Enum, auto
from random import Random

from contratos import temas

EVALUACION_MS = 250  # Cada cuánto publica ESPectre la puntuación.
CALIBRACION_MS = 10_000
UMBRAL = 0.5
CONFIRMAR_INICIO = 4  # Evaluaciones seguidas sobre el umbral (`motion_on_hits`).
CONFIRMAR_FIN = 3  # Evaluaciones seguidas bajo el umbral (`motion_off_hits`).


class Tipo(Enum):
    CONECTAR = auto()
    PUBLICAR = auto()
    DESPEDIRSE = auto()  # Apagado ordenado: la placa avisa de que se va.
    ENMUDECER = auto()  # Apagón: la placa calla y el broker tarda en darse cuenta.


@dataclass(frozen=True)
class Accion:
    ms: int
    sensor_id: str
    tipo: Tipo
    tema: str = ""
    valor: bytes = b""
    retenido: bool = True  # ESPHome retiene por defecto lo que publica.


@dataclass
class _Placa:
    """Lleva la cuenta del tiempo y del estado de una placa mientras genera acciones."""

    sensor_id: str
    azar: Random
    ms: int = 0
    movimiento: bool = False
    _seguidas: int = field(default=0, repr=False)

    def _accion(self, tipo: Tipo) -> Accion:
        return Accion(self.ms, self.sensor_id, tipo)

    def publicar(self, sufijo: str, valor: str | bytes, retenido: bool = True) -> Accion:
        datos = valor.encode() if isinstance(valor, str) else valor
        tema = temas.de_placa(self.sensor_id, sufijo)
        return Accion(self.ms, self.sensor_id, Tipo.PUBLICAR, tema, datos, retenido)

    def arrancar(self) -> Iterator[Accion]:
        yield self._accion(Tipo.CONECTAR)
        yield self.publicar(temas.THRESHOLD, f"{UMBRAL:.2f}")
        yield from self.calibrar()

    def calibrar(self) -> Iterator[Accion]:
        # ESPectre pasa `motion` a «desconocido» al calibrar. Cómo se ve eso en MQTT está
        # por verificar con la placa: aquí no se publica nada hasta terminar.
        yield self.publicar(temas.CALIBRATING, "ON")
        self.ms += CALIBRACION_MS
        yield self.publicar(temas.CALIBRATING, "OFF")
        self.movimiento, self._seguidas = False, 0
        yield self.publicar(temas.MOTION, "OFF")

    def _medir(self, hay_alguien: bool) -> Iterator[Accion]:
        if hay_alguien:
            puntuacion = min(1.0, max(0.6, self.azar.gauss(0.8, 0.08)))
        else:
            puntuacion = min(0.4, max(0.0, self.azar.gauss(0.15, 0.05)))
        yield self.publicar(temas.MOVEMENT, f"{puntuacion:.3f}")
        if (puntuacion > UMBRAL) == self.movimiento:
            self._seguidas = 0
            return
        self._seguidas += 1
        if self._seguidas == (CONFIRMAR_FIN if self.movimiento else CONFIRMAR_INICIO):
            self.movimiento, self._seguidas = not self.movimiento, 0
            yield self.publicar(temas.MOTION, "ON" if self.movimiento else "OFF")

    def pasar_tiempo(self, segundos: float, hay_alguien: bool) -> Iterator[Accion]:
        for _ in range(int(segundos * 1000) // EVALUACION_MS):
            self.ms += EVALUACION_MS
            yield from self._medir(hay_alguien)

    def quieta(self, minimo: float = 5, maximo: float = 15) -> Iterator[Accion]:
        yield from self.pasar_tiempo(self.azar.uniform(minimo, maximo), hay_alguien=False)

    def con_alguien(self, minimo: float = 5, maximo: float = 15) -> Iterator[Accion]:
        yield from self.pasar_tiempo(self.azar.uniform(minimo, maximo), hay_alguien=True)

    def despedirse(self) -> Iterator[Accion]:
        yield self._accion(Tipo.DESPEDIRSE)

    def enmudecer(self) -> Iterator[Accion]:
        yield self._accion(Tipo.ENMUDECER)


def _movimiento(placa: _Placa) -> Iterator[Accion]:
    """Alguien entra y sale de la habitación."""
    yield from placa.arrancar()
    while True:
        yield from placa.quieta()
        yield from placa.con_alguien()


def _tranquila(placa: _Placa) -> Iterator[Accion]:
    """No se mueve nadie."""
    yield from placa.arrancar()
    while True:
        yield from placa.quieta()


def _calibracion(placa: _Placa) -> Iterator[Accion]:
    """La placa se recalibra en mitad de un movimiento."""
    yield from placa.arrancar()
    while True:
        yield from placa.quieta()
        yield from placa.con_alguien()
        yield from placa.calibrar()


def _desconexion(placa: _Placa) -> Iterator[Accion]:
    """La placa se queda sin corriente en mitad de un movimiento y vuelve a los 40 s."""
    while True:
        yield from placa.arrancar()
        yield from placa.quieta()
        yield from placa.con_alguien()
        yield from placa.enmudecer()
        placa.ms += 40_000


def _retenidos(placa: _Placa) -> Iterator[Accion]:
    """La placa se apaga de forma ordenada y deja en el broker un movimiento ya antiguo."""
    while True:
        yield from placa.arrancar()
        yield from placa.quieta()
        yield from placa.con_alguien()
        yield from placa.despedirse()
        placa.ms += 20_000


INVALIDOS: tuple[tuple[str, bytes], ...] = (
    (temas.MOVEMENT, b"1.7"),
    (temas.MOVEMENT, b"-0.2"),
    (temas.MOVEMENT, b"nan"),
    (temas.MOVEMENT, b"abc"),
    (temas.MOVEMENT, b""),
    (temas.MOVEMENT, b"\xff\xfe"),
    (temas.MOVEMENT, b"9" * 5000),
    (temas.MOTION, b"QUIZAS"),
    (temas.CALIBRATING, b"1"),
    (temas.THRESHOLD, b"alto"),
    (temas.STATUS, b"dormido"),
    ("sensor/desconocido/state", b"1"),
)


def _invalidos(placa: _Placa) -> Iterator[Accion]:
    """Movimiento normal con mensajes incorrectos intercalados."""
    # Los errores usan su propio azar: los mensajes válidos son los mismos que en `movimiento`.
    azar = Random(f"invalidos:{placa.sensor_id}")
    for accion in _movimiento(placa):
        yield accion
        if accion.tema.endswith(temas.MOVEMENT) and azar.random() < 0.25:
            sufijo, valor = azar.choice(INVALIDOS)
            tema = temas.de_placa(placa.sensor_id, sufijo)
            yield Accion(accion.ms, placa.sensor_id, Tipo.PUBLICAR, tema, valor, retenido=False)


ESCENARIOS: dict[str, Callable[[_Placa], Iterator[Accion]]] = {
    "movimiento": _movimiento,
    "tranquila": _tranquila,
    "calibracion": _calibracion,
    "desconexion": _desconexion,
    "invalidos": _invalidos,
    "retenidos": _retenidos,
}


def generar(escenario: str, sensor_id: str, semilla: int) -> Iterator[Accion]:
    """Acciones de un sensor, sin fin. Cada sensor tiene su propia secuencia."""
    if not sensor_id.startswith("sim-"):
        raise ValueError("Los sensores simulados empiezan siempre por «sim-»")
    return ESCENARIOS[escenario](_Placa(sensor_id, Random(f"{semilla}:{sensor_id}")))
