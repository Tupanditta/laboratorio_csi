"""Rutas bajo `/api/sesiones`."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from contratos.mensajes import Etiqueta, Modo, NombreSesion, Notas
from contratos.temas import SensorId
from panel.sesiones.logica import DatoNoValido, SensorElegido, SesionDesconocida, Sesiones
from panel.sesiones.ordenes import GrabacionNoDisponible, OrdenRechazada

MAYOR = 2**63 - 1  # Límite de SQLite
Id = Annotated[int, Path(ge=1, le=MAYOR)]
IdBuscado = Annotated[int, Query(ge=1, le=MAYOR)]
Instante = Annotated[int, Query(ge=0, le=MAYOR)]


class _Peticion(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Sensor(_Peticion):
    id: SensorId
    modo: Modo = Modo.ROUTER
    distancia_m: Annotated[float, Field(gt=0, le=100)] | None = None


class Descripcion(_Peticion):
    nombre: NombreSesion
    notas: Notas | None = None
    etiquetas: Annotated[list[Etiqueta], Field(max_length=20)]


class NuevaSesion(Descripcion):
    sensores: Annotated[list[Sensor], Field(min_length=1, max_length=20)]


@contextmanager
def _errores() -> Iterator[None]:
    try:
        yield
    except SesionDesconocida:
        raise HTTPException(404, "Esa sesión no existe") from None
    except DatoNoValido as error:
        raise HTTPException(422, str(error)) from None
    except OrdenRechazada as error:
        raise HTTPException(409, str(error)) from None
    except GrabacionNoDisponible:
        raise HTTPException(503, "El módulo de grabación no responde") from None


def crear_rutas(sesiones: Sesiones) -> APIRouter:
    rutas = APIRouter()

    @rutas.get("")
    def lista(etiqueta: Annotated[list[IdBuscado], Query(max_length=20)] = []) -> dict:  # noqa: B006
        return sesiones.lista(etiqueta)

    @rutas.get("/etiquetas")
    def etiquetas() -> list[dict]:
        return sesiones.etiquetas()

    @rutas.get("/grabacion")
    def grabacion() -> dict:
        return sesiones.grabacion()

    @rutas.get("/comparar")
    def comparar(a: IdBuscado, b: IdBuscado) -> dict:
        with _errores():
            return sesiones.comparar(a, b)

    @rutas.get("/{sesion_id}")
    def ver(sesion_id: Id) -> dict:
        with _errores():
            return sesiones.ver(sesion_id)

    @rutas.get("/{sesion_id}/linea")
    def linea(
        sesion_id: Id, sensor: SensorId, desde: Instante = 0, hasta: Instante = MAYOR
    ) -> dict:
        with _errores():
            return sesiones.linea(sesion_id, sensor, desde, hasta)

    @rutas.get("/{sesion_id}/instante")
    def instante(sesion_id: Id, sensor: SensorId, instante: Instante) -> dict:
        with _errores():
            return sesiones.instante(sesion_id, sensor, instante)

    @rutas.post("", status_code=201)
    def iniciar(datos: NuevaSesion) -> dict:
        elegidos = [SensorElegido(s.id, s.modo, s.distancia_m) for s in datos.sensores]
        with _errores():
            sesion_id = sesiones.iniciar(datos.nombre, datos.notas, datos.etiquetas, elegidos)
        return {"id": sesion_id}

    @rutas.post("/{sesion_id}/detener", status_code=204)
    def detener(sesion_id: Id) -> None:
        with _errores():
            sesiones.detener(sesion_id)

    @rutas.put("/{sesion_id}", status_code=204)
    def corregir(sesion_id: Id, datos: Descripcion) -> None:
        with _errores():
            sesiones.corregir(sesion_id, datos.nombre, datos.notas, datos.etiquetas)

    @rutas.delete("/{sesion_id}", status_code=204)
    def eliminar(sesion_id: Id) -> None:
        with _errores():
            sesiones.eliminar(sesion_id)

    return rutas
