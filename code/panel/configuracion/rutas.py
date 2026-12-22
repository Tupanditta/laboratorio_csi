"""Rutas bajo `/api/configuracion`."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from panel.configuracion.datos import Antena, Habitacion, Sensor, Uso
from panel.configuracion.logica import Casa, Conflicto, DatoNoValido, NoExiste, Resumen, YaAsignado

MAYOR_ID = 2**63 - 1  # Límite de SQLite
Texto = Annotated[str, Field(max_length=200)]  # El límite real lo pone la lógica.
HabitacionId = Annotated[int, Path(ge=1, le=MAYOR_ID)]


class _Peticion(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NuevaHabitacion(_Peticion):
    nombre: Texto


class CambiosHabitacion(_Peticion):
    nombre: Texto | None = None
    activa: StrictBool | None = None


class NuevoSensor(_Peticion):
    id: Texto
    nombre: Texto
    uso: Uso
    antena: Antena


class CambiosSensor(_Peticion):
    nombre: Texto | None = None
    uso: Uso | None = None
    antena: Antena | None = None
    activo: StrictBool | None = None


class NuevaAsignacion(_Peticion):
    habitacion_id: Annotated[int, Field(ge=1, le=MAYOR_ID, strict=True)]
    trasladar: StrictBool = False


@contextmanager
def _errores() -> Iterator[None]:
    try:
        yield
    except DatoNoValido as error:
        raise HTTPException(422, str(error)) from None
    except NoExiste as error:
        raise HTTPException(404, str(error)) from None
    except Conflicto as error:
        raise HTTPException(409, str(error)) from None


def crear_rutas(casa: Casa) -> APIRouter:
    rutas = APIRouter()

    @rutas.get("")
    def ver() -> Resumen:
        return casa.resumen()

    @rutas.post("/habitaciones", status_code=201)
    def crear_habitacion(datos: NuevaHabitacion) -> Habitacion:
        with _errores():
            return casa.crear_habitacion(datos.nombre)

    @rutas.patch("/habitaciones/{habitacion_id}")
    def cambiar_habitacion(habitacion_id: HabitacionId, datos: CambiosHabitacion) -> Habitacion:
        with _errores():
            return casa.cambiar_habitacion(habitacion_id, **datos.model_dump())

    @rutas.post("/sensores", status_code=201)
    def registrar_sensor(datos: NuevoSensor) -> Sensor:
        with _errores():
            return casa.registrar_sensor(datos.id, datos.nombre, datos.uso, datos.antena)

    @rutas.patch("/sensores/{sensor_id}")
    def cambiar_sensor(sensor_id: str, datos: CambiosSensor) -> Sensor:
        with _errores():
            return casa.cambiar_sensor(sensor_id, **datos.model_dump())

    @rutas.put("/sensores/{sensor_id}/asignacion", response_model=Sensor)
    def asignar(sensor_id: str, datos: NuevaAsignacion) -> Sensor | JSONResponse:
        with _errores():
            try:
                return casa.asignar(sensor_id, datos.habitacion_id, datos.trasladar)
            except YaAsignado as error:
                # Distinto de los demás conflictos: se resuelve repitiendo con `trasladar`.
                return JSONResponse({"detail": str(error), "confirmar": "trasladar"}, 409)

    return rutas
