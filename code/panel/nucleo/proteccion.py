"""Filtro por el que pasan todas las peticiones.

Todo está cerrado salvo lo que figura en `PUBLICAS`: una ruta nueva queda
protegida sin hacer nada (RNF-20).
"""

import logging

from anyio import to_thread
from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import cookie_parser
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from panel.acceso import COOKIE, Acceso, AccesoNoDisponible

registro = logging.getLogger("panel")
PUBLICAS = frozenset({("POST", "/api/acceso/entrar")})
SOLO_LECTURA = frozenset({"GET", "HEAD"})


def _seccion(ruta: str) -> str | None:
    partes = ruta.split("/")
    return partes[2] if len(partes) > 2 and partes[1] == "api" else None


class Proteccion:
    def __init__(self, app: ASGIApp, acceso: Acceso, origen: str, caidas: frozenset[str]):
        self._app = app
        self._acceso = acceso
        self._origen = origen
        self._caidas = caidas

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self._app(scope, receive, send)
            return
        if scope["type"] != "http":
            # No se usan WebSockets: se rechazan antes de llegar a ninguna ruta.
            await send({"type": "websocket.close", "code": 1008})
            return

        empezada = False

        async def enviar(mensaje: Message) -> None:
            nonlocal empezada
            if mensaje["type"] == "http.response.start":
                empezada = True
                cabeceras = MutableHeaders(scope=mensaje)
                cabeceras.setdefault("Cache-Control", "no-store")
                cabeceras["X-Content-Type-Options"] = "nosniff"
                cabeceras["Referrer-Policy"] = "no-referrer"
                cabeceras["X-Frame-Options"] = "DENY"
            await send(mensaje)

        rechazo = await self._revisar(scope)
        if rechazo is not None:
            await rechazo(scope, receive, enviar)
            return
        try:
            await self._app(scope, receive, enviar)
        except Exception:
            # El fallo de una sección no afecta a las demás (RNF-04).
            seccion = _seccion(scope["path"])
            registro.exception("Error en la sección %s", seccion)
            if empezada:
                raise  # Ya se había enviado una parte: solo queda cortar la conexión.
            await self._no_disponible(seccion)(scope, receive, enviar)

    @staticmethod
    def _no_disponible(seccion: str | None) -> JSONResponse:
        return JSONResponse({"detail": "No disponible", "seccion": seccion}, 503)

    async def _revisar(self, scope: Scope) -> JSONResponse | None:
        """Devuelve la respuesta de rechazo, o None si la petición puede seguir."""
        cabeceras = Headers(scope=scope)
        metodo, ruta = scope["method"], scope["path"]
        if metodo not in SOLO_LECTURA and cabeceras.get("origin") != self._origen:
            return JSONResponse({"detail": "Origen no permitido"}, 403)
        if (metodo, ruta) in PUBLICAS:
            return None

        token = cookie_parser(cabeceras.get("cookie", "")).get(COOKIE)
        try:
            usuario = await to_thread.run_sync(self._acceso.identificar, token) if token else None
        except AccesoNoDisponible as error:
            registro.error("Acceso no disponible: %s", error)
            return JSONResponse({"detail": "Acceso no disponible"}, 503)
        if usuario is None:
            return JSONResponse({"detail": "Hay que iniciar sesión"}, 401)
        scope.setdefault("state", {})["usuario"] = usuario
        if (seccion := _seccion(ruta)) in self._caidas:
            return self._no_disponible(seccion)
        return None
