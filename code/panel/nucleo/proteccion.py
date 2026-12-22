"""Filtro por el que pasan todas las peticiones.

Todo está cerrado salvo lo que figura en `PUBLICAS`: una ruta nueva queda
protegida sin hacer nada (RNF-20).
"""

import logging
import time
from collections.abc import Set
from urllib.parse import quote

from anyio import to_thread
from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import cookie_parser
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from panel.acceso import COOKIE, Acceso, AccesoNoDisponible
from panel.comun.seccion import Usuario
from panel.nucleo.paginas import ENTRADA, RECURSOS_PUBLICOS

registro = logging.getLogger("panel")
PUBLICAS = frozenset(
    {("POST", "/api/acceso/entrar"), ("GET", ENTRADA)} | {("GET", r) for r in RECURSOS_PUBLICOS}
)
SOLO_LECTURA = frozenset({"GET", "HEAD"})
# Los flujos en vivo se cierran si la sesión deja de valer (design.md: 60 s como máximo).
REVISAR_SESION_S = 30


# Solo se ejecuta y se carga lo que sirve el propio panel (RES-31).
CONTENIDO_PERMITIDO = "; ".join(
    (
        "default-src 'none'",
        *(f"{tipo}-src 'self'" for tipo in ("script", "style", "font", "img", "connect")),
        "manifest-src 'self'",
        "form-action 'self'",
        "base-uri 'none'",
        "frame-ancestors 'none'",
    )
)


def _es_pagina(metodo: str, ruta: str, cabeceras: Headers) -> bool:
    """Alguien ha abierto la dirección en un navegador, y no un programa ni otra página."""
    return (
        metodo == "GET"
        and not ruta.startswith(("/api/", "/recursos/"))
        and "text/html" in cabeceras.get("accept", "")
    )


def _seccion(ruta: str) -> str | None:
    partes = ruta.split("/")
    return partes[2] if len(partes) > 2 and partes[1] == "api" else None


def _consulta(scope: Scope) -> str:
    return scope.get("query_string", b"").decode("latin-1")


class _SesionCaducada(Exception):
    pass


class Proteccion:
    def __init__(self, app: ASGIApp, acceso: Acceso, origen: str, caidas: Set[str]):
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

        empezada = caducada = False
        revisar_en = time.monotonic() + REVISAR_SESION_S

        async def enviar(mensaje: Message) -> None:
            nonlocal empezada, caducada, revisar_en
            if empezada and time.monotonic() >= revisar_en:
                if not await self._sigue_valiendo(scope):
                    caducada = True
                    await send({"type": "http.response.body", "body": b"", "more_body": False})
                    raise _SesionCaducada
                revisar_en = time.monotonic() + REVISAR_SESION_S
            if mensaje["type"] == "http.response.start":
                empezada = True
                cabeceras = MutableHeaders(scope=mensaje)
                cabeceras.setdefault("Cache-Control", "no-store")
                cabeceras["X-Content-Type-Options"] = "nosniff"
                cabeceras["Referrer-Policy"] = "no-referrer"
                cabeceras["X-Frame-Options"] = "DENY"
                cabeceras["Content-Security-Policy"] = CONTENIDO_PERMITIDO
            await send(mensaje)

        rechazo = await self._revisar(scope)
        if rechazo is not None:
            await rechazo(scope, receive, enviar)
            return
        try:
            await self._app(scope, receive, enviar)
        except Exception:
            if caducada:
                return
            # El fallo de una sección no afecta a las demás (RNF-04).
            seccion = _seccion(scope["path"])
            registro.exception("Error en la sección %s", seccion)
            if empezada:
                raise  # Ya se había enviado una parte: solo queda cortar la conexión.
            await self._no_disponible(seccion)(scope, receive, enviar)

    @staticmethod
    def _no_disponible(seccion: str | None) -> JSONResponse:
        return JSONResponse({"detail": "No disponible", "seccion": seccion}, 503)

    async def _identificar(self, scope: Scope) -> Usuario | None:
        token = cookie_parser(Headers(scope=scope).get("cookie", "")).get(COOKIE)
        return await to_thread.run_sync(self._acceso.identificar, token) if token else None

    async def _sigue_valiendo(self, scope: Scope) -> bool:
        try:
            return await self._identificar(scope) == scope["state"].get("usuario")
        except AccesoNoDisponible:
            return False

    async def _revisar(self, scope: Scope) -> Response | None:
        """Devuelve la respuesta de rechazo, o None si la petición puede seguir."""
        cabeceras = Headers(scope=scope)
        metodo, ruta = scope["method"], scope["path"]
        if metodo not in SOLO_LECTURA and cabeceras.get("origin") != self._origen:
            return JSONResponse({"detail": "Origen no permitido"}, 403)
        if (metodo, ruta) in PUBLICAS:
            return None

        def rechazar(codigo: int, detalle: str) -> Response:
            if _es_pagina(metodo, ruta, cabeceras):
                pedida = ruta + ("?" + consulta if (consulta := _consulta(scope)) else "")
                return RedirectResponse(f"{ENTRADA}?ir={quote(pedida, safe='')}", 303)
            return JSONResponse({"detail": detalle}, codigo)

        try:
            usuario = await self._identificar(scope)
        except AccesoNoDisponible as error:
            registro.error("Acceso no disponible: %s", error)
            return rechazar(503, "Acceso no disponible")
        if usuario is None:
            return rechazar(401, "Hay que iniciar sesión")
        scope.setdefault("state", {})["usuario"] = usuario
        if (seccion := _seccion(ruta)) in self._caidas:
            return self._no_disponible(seccion)
        return None
