"""Lo que comparten las secciones que leen `eventos.db`."""

from enum import StrEnum

VERSION_EVENTOS = 1  # Esquema que se sabe leer

# Si `ingesta` se para, la base conserva el último estado, que ya no es cierto (RF-02).
# Mientras conoce el movimiento, lo guarda una vez por segundo.
CADUCA_MS = 15_000
CADUCA_CALIBRANDO_MS = 300_000  # Al calibrar puede no guardar nada hasta que termina.


class Valor(StrEnum):
    """De más a menos prioritario cuando una habitación tiene varios sensores.

    «Sin movimiento» es el último: solo se puede decir si todos dan datos.
    """

    MOVIMIENTO = "movimiento"
    SIN_DATOS = "sin_datos"
    CALIBRANDO = "calibrando"
    SIN_MOVIMIENTO = "sin_movimiento"


def valor_actual(
    conectado: bool,
    calibrando: bool | None,
    movimiento: bool | None,
    actualizado_en: int,
    ahora: int,
) -> Valor:
    """Lo que se puede afirmar de un sensor a partir de lo último guardado."""
    antiguedad = ahora - actualizado_en
    if not conectado:
        return Valor.SIN_DATOS
    if calibrando:
        return Valor.CALIBRANDO if antiguedad <= CADUCA_CALIBRANDO_MS else Valor.SIN_DATOS
    if movimiento is None or antiguedad > CADUCA_MS:
        return Valor.SIN_DATOS
    return Valor.MOVIMIENTO if movimiento else Valor.SIN_MOVIMIENTO
