"""Rutas bajo `/api/salud`."""

from dataclasses import asdict

from fastapi import APIRouter

from panel.salud.logica import Salud


def crear_rutas(salud: Salud) -> APIRouter:
    rutas = APIRouter()

    @rutas.get("")
    def ver() -> dict:
        informe = asdict(salud.informe())
        broker = {
            "estado": informe.pop("broker"),
            "ultima_senal": informe.pop("broker_ultima_senal"),
        }
        return {"broker": broker} | informe

    return rutas
