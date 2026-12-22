"""Rutas bajo `/api/estado`."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import asdict

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from panel.comun.flujo import evento
from panel.estado.datos import DatosNoDisponibles
from panel.estado.logica import Estado

registro = logging.getLogger("panel")
CONSULTAR_S = 1  # design.md, sección 10.2
SIN_NOVEDAD_S = 5  # Aunque nada cambie, para que se note que el panel sigue ahí.


def _describir(estado: Estado) -> dict:
    return {"habitaciones": [asdict(h) for h in estado.habitaciones()]}


async def transmitir(estado: Estado) -> AsyncIterator[str]:
    """Eventos `estado` y, si no se puede leer, `no_disponible`. Sin fin: reintenta solo."""
    anterior, enviado_en = None, 0.0
    while True:
        try:
            # En otro hilo: una base bloqueada no debe detener al resto del panel.
            tipo, datos = "estado", await asyncio.to_thread(_describir, estado)
        except DatosNoDisponibles as error:
            tipo, datos = "no_disponible", {}
            if anterior is None or anterior[0] != tipo:
                registro.warning("Estado no disponible: %s", error)
        ahora = time.monotonic()
        if (tipo, datos) != anterior or ahora - enviado_en >= SIN_NOVEDAD_S:
            anterior, enviado_en = (tipo, datos), ahora
            yield evento(tipo, {"hora": estado.hora} | datos)
        await asyncio.sleep(CONSULTAR_S)


def crear_rutas(estado: Estado) -> APIRouter:
    rutas = APIRouter()

    @rutas.get("")
    def ver() -> dict:
        try:
            return {"hora": estado.hora} | _describir(estado)
        except DatosNoDisponibles as error:
            registro.warning("Estado no disponible: %s", error)
            raise HTTPException(503, "No disponible") from None

    @rutas.get("/vivo")
    async def ver_en_vivo() -> StreamingResponse:
        return StreamingResponse(transmitir(estado), media_type="text/event-stream")

    return rutas
