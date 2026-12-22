"""Rutas bajo `/api/laboratorio`."""

import asyncio
import json
import time
from collections.abc import AsyncIterator, Callable

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from contratos.temas import SensorId
from panel.laboratorio.logica import Vivo

ENVIAR_S = 0.2  # Como mínimo 4 veces por segundo (RNF-26)
SIN_NOVEDAD_S = 1  # Aunque no haya datos, para que se note que el panel sigue ahí.


def _evento(tipo: str, datos: dict) -> str:
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    return f"event: {tipo}\ndata: {texto}\n\n"


async def transmitir(
    vivo: Vivo, sensor_id: str, hay_broker: Callable[[], bool]
) -> AsyncIterator[str]:
    """Eventos `sensor` (estado y algoritmos, si cambian) y `datos`, sin fin."""
    numero, version, enviado_en, broker = vivo.numero, None, 0.0, None
    while True:
        nueva, ficha = vivo.ficha(sensor_id)
        if nueva != version:
            version = nueva
            yield _evento("sensor", ficha)
        numero, datos = vivo.desde(sensor_id, numero)
        hay_datos = datos["lecturas"] or datos["csi"] or datos["trazas"]
        ahora, conectado = time.monotonic(), hay_broker()
        if hay_datos or conectado != broker or ahora - enviado_en >= SIN_NOVEDAD_S:
            enviado_en, broker = ahora, conectado
            yield _evento("datos", {"broker": conectado} | datos)
        await asyncio.sleep(ENVIAR_S)


def crear_rutas(vivo: Vivo, hay_broker: Callable[[], bool]) -> APIRouter:
    rutas = APIRouter()

    @rutas.get("")
    def ver() -> dict:
        return {"broker": hay_broker(), "sensores": vivo.sensores()}

    @rutas.get("/{sensor_id}/vivo")
    async def ver_en_vivo(sensor_id: SensorId) -> StreamingResponse:
        return StreamingResponse(
            transmitir(vivo, sensor_id, hay_broker), media_type="text/event-stream"
        )

    return rutas
