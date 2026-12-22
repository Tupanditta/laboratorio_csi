"""Construye la aplicación web a partir de las secciones."""

import importlib
import logging
from collections.abc import Callable, Mapping

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from panel.acceso import AccesoNoDisponible, crear_acceso
from panel.comun.seccion import Papel, Seccion
from panel.config import Config
from panel.nucleo.proteccion import Proteccion

registro = logging.getLogger("panel")


def _cargar(nombre: str) -> Callable[[Config], Seccion]:
    # Se importa al crear la aplicación: si una sección falla, las demás arrancan.
    return lambda config: importlib.import_module(f"panel.{nombre}").crear(config)


# Secciones además de `acceso`, que es la única imprescindible.
SECCIONES: Mapping[str, Callable[[Config], Seccion]] = {
    nombre: _cargar(nombre) for nombre in ("configuracion",)
}


def _exigir(papel: Papel):
    def comprobar(peticion: Request) -> None:
        if not peticion.state.usuario.puede(papel):
            raise HTTPException(403, "No tienes permiso para usar esta sección")

    return Depends(comprobar)


def _peticion_incorrecta(_peticion: Request, _error: Exception) -> JSONResponse:
    # La respuesta por defecto repite lo recibido, que puede incluir una contraseña.
    return JSONResponse({"detail": "Petición incorrecta"}, 422)


def _acceso_no_disponible(_peticion: Request, error: Exception) -> JSONResponse:
    registro.error("Acceso no disponible: %s", error)
    return JSONResponse({"detail": "Acceso no disponible"}, 503)


def crear(
    config: Config, secciones: Mapping[str, Callable[[Config], Seccion]] = SECCIONES
) -> FastAPI:
    # Sin documentación automática: describiría la API a quien no ha iniciado sesión.
    app = FastAPI(title="Laboratorio", openapi_url=None, docs_url=None, redoc_url=None)
    app.add_exception_handler(RequestValidationError, _peticion_incorrecta)
    app.add_exception_handler(AccesoNoDisponible, _acceso_no_disponible)

    acceso = crear_acceso(config.datos)
    app.include_router(acceso.rutas, prefix="/api/acceso")

    caidas = set()
    for nombre, cargar in secciones.items():
        try:
            seccion = cargar(config)
            app.include_router(
                seccion.rutas, prefix=f"/api/{nombre}", dependencies=[_exigir(seccion.papel)]
            )
        except Exception:
            registro.exception("La sección %s no se ha podido cargar", nombre)
            caidas.add(nombre)

    app.add_middleware(Proteccion, acceso=acceso, origen=config.origen, caidas=frozenset(caidas))
    return app
