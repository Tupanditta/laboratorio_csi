"""Rutas bajo `/api/historico`."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from panel.historico.datos import HistoricoNoDisponible, Posicion
from panel.historico.logica import Filtro, Historico, PeriodoNoValido

registro = logging.getLogger("panel")
MAYOR = 2**53  # Los números más grandes pierden precisión en el navegador.
Instante = Annotated[int | None, Query(ge=0, le=MAYOR)]
Id = Annotated[int | None, Query(ge=1, le=MAYOR)]
Cursor = Annotated[str | None, Query(pattern=r"^[0-9]{1,15}:[0-9a-f-]{1,36}\z")]


@contextmanager
def _errores() -> Iterator[None]:
    try:
        yield
    except PeriodoNoValido as error:
        raise HTTPException(422, str(error)) from None
    except HistoricoNoDisponible as error:
        registro.warning("Histórico no disponible: %s", error)
        raise HTTPException(503, "No disponible") from None


def _periodo(desde: Instante = None, hasta: Instante = None, habitacion: Id = None) -> Filtro:
    return Filtro(desde, hasta, habitacion)


Periodo = Annotated[Filtro, Depends(_periodo)]


def crear_rutas(historico: Historico) -> APIRouter:
    rutas = APIRouter()

    @rutas.get("/habitaciones")
    def habitaciones() -> list[dict]:
        with _errores():
            return [h._asdict() for h in historico.habitaciones()]

    @rutas.get("/eventos")
    def eventos(periodo: Periodo, sin_asignar: bool = False, cursor: Cursor = None) -> dict:
        if sin_asignar and periodo.habitacion_id is not None:
            raise HTTPException(422, "Elige una habitación o «sin asignar», no ambas")
        filtro = Filtro(periodo.desde, periodo.hasta, periodo.habitacion_id, sin_asignar)
        tras = None
        if cursor is not None:
            inicio, evento_id = cursor.split(":")
            tras = Posicion(int(inicio), evento_id)
        with _errores():
            filtro = historico.completar(filtro)
            pagina, siguiente = historico.movimientos(filtro, tras)
        return {
            "desde": filtro.desde,
            "hasta": filtro.hasta,
            "eventos": [asdict(m) for m in pagina],
            "siguiente": siguiente and f"{siguiente.inicio}:{siguiente.evento_id}",
        }

    @rutas.get("/huecos")
    def huecos(periodo: Periodo) -> dict:
        with _errores():
            filtro = historico.completar(periodo)
            encontrados, recortados = historico.huecos(filtro)
        return {
            "desde": filtro.desde,
            "hasta": filtro.hasta,
            "huecos": [asdict(h) for h in encontrados],
            "recortados": recortados,
        }

    return rutas
