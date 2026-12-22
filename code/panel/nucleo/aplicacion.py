"""Construye la aplicación web a partir de las secciones."""

import importlib
import logging
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from panel.acceso import AccesoNoDisponible, crear_acceso
from panel.comun.seccion import Papel, Seccion
from panel.config import Config
from panel.nucleo import paginas
from panel.nucleo.proteccion import Proteccion

registro = logging.getLogger("panel")


def _cargar(nombre: str) -> Callable[[Config], Seccion]:
    # Se importa al crear la aplicación: si una sección falla, las demás arrancan.
    return lambda config: importlib.import_module(f"panel.{nombre}").crear(config)


# Secciones además de `acceso`, que es la única imprescindible.
SECCIONES: Mapping[str, Callable[[Config], Seccion]] = {
    nombre: _cargar(nombre)
    for nombre in ("estado", "historico", "configuracion", "laboratorio", "sesiones", "salud")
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
    cargadas: list[Seccion] = []
    caidas: set[str] = set()

    @asynccontextmanager
    async def en_marcha(_app: FastAPI) -> AsyncIterator[None]:
        for seccion in cargadas:
            if seccion.arrancar is not None:
                try:
                    seccion.arrancar()
                except Exception:
                    registro.exception("La sección %s no ha podido arrancar", seccion.nombre)
                    caidas.add(seccion.nombre)
        yield
        for seccion in cargadas:
            if seccion.parar is not None and seccion.nombre not in caidas:
                try:
                    seccion.parar()
                except Exception:
                    registro.exception("La sección %s no se ha cerrado bien", seccion.nombre)

    # Sin documentación automática: describiría la API a quien no ha iniciado sesión.
    app = FastAPI(
        title="Laboratorio", lifespan=en_marcha, openapi_url=None, docs_url=None, redoc_url=None
    )
    app.add_exception_handler(RequestValidationError, _peticion_incorrecta)
    app.add_exception_handler(AccesoNoDisponible, _acceso_no_disponible)

    acceso = crear_acceso(config.datos)
    app.include_router(acceso.rutas, prefix="/api/acceso")

    for nombre, cargar in secciones.items():
        try:
            seccion = cargar(config)
            app.include_router(
                seccion.rutas, prefix=f"/api/{nombre}", dependencies=[_exigir(seccion.papel)]
            )
            cargadas.append(seccion)
        except Exception:
            registro.exception("La sección %s no se ha podido cargar", nombre)
            caidas.add(nombre)

    app.include_router(paginas.crear_rutas({s.nombre: s.papel for s in cargadas}, caidas))
    app.add_middleware(Proteccion, acceso=acceso, origen=config.origen, caidas=caidas)
    return app
