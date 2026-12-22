import asyncio
import json

import pytest

from panel.comun.eventos import CADUCA_CALIBRANDO_MS, CADUCA_MS, Valor
from panel.estado import rutas
from panel.estado.datos import DatosNoDisponibles, Habitacion, SensorAsignado, Situacion
from panel.estado.logica import Estado
from panel.estado.rutas import transmitir

AHORA = 1_000_000
QUIETO = Situacion(True, False, False, AHORA, ultimo_fin=600, ultima_incidencia=500)
MOVIENDO = Situacion(True, False, True, AHORA, evento_inicio=700, ultimo_fin=600)
CALIBRANDO = Situacion(True, True, None, AHORA - 20_000, ultimo_fin=600, ultima_incidencia=800)
APAGADO = Situacion(False, None, None, AHORA, ultimo_fin=600, ultima_incidencia=900)


def con(situacion, **cambios):
    return Situacion(**(vars(situacion) | cambios))


def ver(*situaciones, asignado=0):
    """Estado de una habitación con un sensor por cada situación."""
    sensores = tuple(SensorAsignado(f"c6-{n}", asignado) for n in range(len(situaciones)))
    vistas = {s.sensor_id: v for s, v in zip(sensores, situaciones, strict=True) if v is not None}
    estado = Estado(lambda: ([Habitacion(1, "Salón", sensores)], vistas), lambda: AHORA)
    (habitacion,) = estado.habitaciones()
    return habitacion.estado, habitacion.desde


@pytest.mark.parametrize(
    ("situacion", "estado", "desde"),
    [
        (MOVIENDO, Valor.MOVIMIENTO, 700),
        (QUIETO, Valor.SIN_MOVIMIENTO, 600),
        (con(QUIETO, ultima_incidencia=650), Valor.SIN_MOVIMIENTO, 650),
        (con(QUIETO, ultimo_fin=None, ultima_incidencia=None), Valor.SIN_MOVIMIENTO, None),
        (CALIBRANDO, Valor.CALIBRANDO, 800),
        (APAGADO, Valor.SIN_DATOS, 900),
        (None, Valor.SIN_DATOS, None),
        # Conectado, pero sin lecturas útiles.
        (con(QUIETO, movimiento=None, actualizado_en=950), Valor.SIN_DATOS, 950),
    ],
)
def test_un_sensor(situacion, estado, desde):
    assert ver(situacion) == (estado, desde)


@pytest.mark.parametrize("situacion", [QUIETO, MOVIENDO])
def test_si_la_ingesta_se_para_el_estado_caduca(situacion):
    """Lo último guardado no puede pasar por el estado actual (RF-02)."""
    limite = AHORA - CADUCA_MS
    assert ver(con(situacion, actualizado_en=limite))[0] is not Valor.SIN_DATOS
    assert ver(con(situacion, actualizado_en=limite - 1)) == (Valor.SIN_DATOS, limite - 1)


def test_una_calibracion_sin_noticias_tambien_caduca():
    antiguo = AHORA - CADUCA_CALIBRANDO_MS - 1
    assert ver(con(CALIBRANDO, actualizado_en=antiguo)) == (Valor.SIN_DATOS, antiguo)


@pytest.mark.parametrize(
    ("situaciones", "estado", "desde"),
    [
        ((QUIETO, MOVIENDO, APAGADO), Valor.MOVIMIENTO, 700),
        ((MOVIENDO, con(MOVIENDO, evento_inicio=650)), Valor.MOVIMIENTO, 650),
        ((QUIETO, con(QUIETO, ultimo_fin=640)), Valor.SIN_MOVIMIENTO, 640),
        ((QUIETO, APAGADO), Valor.SIN_DATOS, 900),
        ((QUIETO, CALIBRANDO), Valor.CALIBRANDO, 800),
        ((CALIBRANDO, APAGADO), Valor.SIN_DATOS, 900),
        ((APAGADO, None), Valor.SIN_DATOS, None),
    ],
)
def test_varios_sensores(situaciones, estado, desde):
    assert ver(*situaciones) == (estado, desde)


def test_lo_anterior_al_traslado_es_de_otra_habitacion():
    assert ver(MOVIENDO, asignado=720) == (Valor.MOVIMIENTO, 720)
    assert ver(QUIETO, asignado=720) == (Valor.SIN_MOVIMIENTO, 720)


def test_flujo(monkeypatch):
    monkeypatch.setattr(rutas, "CONSULTAR_S", 0)
    monkeypatch.setattr(rutas, "SIN_NOVEDAD_S", 0.05)
    situacion = [QUIETO]

    def leer():
        if situacion[0] is None:
            raise DatosNoDisponibles("no está")
        return [Habitacion(1, "Salón", (SensorAsignado("c6-1", 0),))], {"c6-1": situacion[0]}

    async def recorrer():
        flujo = transmitir(Estado(leer, lambda: AHORA))

        async def siguiente():
            tipo, datos = (await anext(flujo)).removesuffix("\n\n").split("\n")
            datos = json.loads(datos.removeprefix("data: "))
            assert datos["hora"] == AHORA
            return tipo.removeprefix("event: "), [
                h["estado"] for h in datos.get("habitaciones", [])
            ]

        assert await siguiente() == ("estado", ["sin_movimiento"])
        situacion[0] = MOVIENDO
        assert await siguiente() == ("estado", ["movimiento"])
        assert await siguiente() == ("estado", ["movimiento"])  # Sin novedades, avisa igual.
        situacion[0] = None
        assert await siguiente() == ("no_disponible", [])
        situacion[0] = QUIETO
        assert await siguiente() == ("estado", ["sin_movimiento"])  # Se recupera solo.
        await flujo.aclose()

    asyncio.run(asyncio.wait_for(recorrer(), 5))
