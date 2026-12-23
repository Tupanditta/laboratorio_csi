"""Rutas bajo `/api/sesiones`."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from contratos.mensajes import (
    Carpetas,
    Etiqueta,
    Modo,
    NombreCarpeta,
    NombreSesion,
    Notas,
    SesionId,
)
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
    carpetas: Carpetas = ()


class Carpeta(_Peticion):
    nombre: NombreCarpeta


class Organizacion(_Peticion):
    sesiones: Annotated[list[SesionId], Field(min_length=1, max_length=1000)]
    anadir: Carpetas = ()
    quitar: Carpetas = ()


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
    def lista(
        etiqueta: Annotated[list[IdBuscado], Query(max_length=20)] = [],  # noqa: B006
        carpeta: IdBuscado | None = None,
        sin_carpeta: bool = False,
    ) -> dict:
        return sesiones.lista(etiqueta, carpeta, sin_carpeta)

    @rutas.get("/etiquetas")
    def etiquetas() -> list[dict]:
        return sesiones.etiquetas()

    @rutas.get("/grabacion")
    def grabacion() -> dict:
        return sesiones.grabacion()

    @rutas.get("/carpetas")
    def carpetas() -> dict:
        return sesiones.carpetas()

    @rutas.post("/carpetas", status_code=201)
    def crear_carpeta(datos: Carpeta) -> dict:
        with _errores():
            return {"id": sesiones.crear_carpeta(datos.nombre)}

    @rutas.post("/carpetas/organizar", status_code=204)
    def organizar(datos: Organizacion) -> None:
        with _errores():
            sesiones.organizar(datos.sesiones, datos.anadir, datos.quitar)

    @rutas.put("/carpetas/{carpeta_id}", status_code=204)
    def renombrar_carpeta(carpeta_id: Id, datos: Carpeta) -> None:
        with _errores():
            sesiones.renombrar_carpeta(carpeta_id, datos.nombre)

    @rutas.delete("/carpetas/{carpeta_id}", status_code=204)
    def eliminar_carpeta(carpeta_id: Id) -> None:
        with _errores():
            sesiones.eliminar_carpeta(carpeta_id)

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
            sesion_id = sesiones.iniciar(
                datos.nombre, datos.notas, datos.etiquetas, elegidos, datos.carpetas
            )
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
