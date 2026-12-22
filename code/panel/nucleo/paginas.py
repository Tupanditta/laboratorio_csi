"""Páginas del panel y sus recursos (interfaz.md, sección 5).

El menú se escribe con las secciones que hay y que el usuario puede usar. Lo que muestra
cada página lo pone después el código de su sección.
"""

import mimetypes
from collections.abc import Mapping, Set
from html import escape
from pathlib import Path
from string import Template
from typing import NamedTuple

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from starlette.staticfiles import StaticFiles

from panel.comun.seccion import Papel, Usuario

PANEL = Path(__file__).resolve().parents[1]
INICIO = "/estado"
EN_BARRA = 5  # Botones que caben abajo en el móvil; con más, el último es «Más».

# El tipo de un archivo no debe depender de cómo esté configurado el sistema.
for _tipo, _extension in (
    ("text/javascript", ".js"),
    ("text/css", ".css"),
    ("font/woff2", ".woff2"),
    ("image/svg+xml", ".svg"),
    ("application/manifest+json", ".webmanifest"),
):
    mimetypes.add_type(_tipo, _extension)

# Lo único que se entrega sin sesión: la página de entrada y lo que necesita (RNF-20).
ENTRADA = "/entrar"
RECURSOS_PUBLICOS = frozenset(
    f"/recursos/{ruta}"
    for ruta in (
        "acceso/entrar.css",
        "acceso/entrar.js",
        "comun/api.js",
        "comun/estilos.css",
        "comun/icono-180.png",
        "comun/icono-192.png",
        "comun/icono-512.png",
        "comun/icono.svg",
        "comun/iconos.svg",
        "comun/letras/archivo.woff2",
        "comun/letras/plus-jakarta-sans.woff2",
        "comun/letras/spline-sans-mono.woff2",
        "comun/manifest.webmanifest",
        "comun/tema.js",
    )
)


class Pagina(NamedTuple):
    titulo: str
    icono: str


# En el orden del menú.
PAGINAS: Mapping[str, Pagina] = {
    "estado": Pagina("Estado", "estado"),
    "historico": Pagina("Histórico", "historico"),
    "laboratorio": Pagina("Laboratorio", "laboratorio"),
    "sesiones": Pagina("Sesiones", "sesiones"),
    "configuracion": Pagina("Configuración", "configuracion"),
    "salud": Pagina("Salud", "salud"),
}


def _icono(nombre: str) -> str:
    return (
        f'<svg class="icono" aria-hidden="true">'
        f'<use href="/recursos/comun/iconos.svg#{nombre}"></use></svg>'
    )


def _enlace(nombre: str, actual: str) -> str:
    marca = ' aria-current="page"' if nombre == actual else ""
    titulo, icono = PAGINAS[nombre]
    return f'<a href="/{nombre}"{marca}>{_icono(icono)}<span>{escape(titulo)}</span></a>'


def _barra(nombres: list[str], actual: str) -> str:
    """La navegación del móvil. Si no caben todas, las últimas van en «Más»."""
    if len(nombres) <= EN_BARRA:
        return "".join(_enlace(nombre, actual) for nombre in nombres)
    visibles, resto = nombres[: EN_BARRA - 1], nombres[EN_BARRA - 1 :]
    marca = ' class="actual"' if actual in resto else ""
    return (
        "".join(_enlace(nombre, actual) for nombre in visibles)
        + f"<details{marca}><summary>{_icono('mas')}<span>Más</span></summary>"
        + f'<div class="desplegable">{"".join(_enlace(n, actual) for n in resto)}</div></details>'
    )


class _Recursos(StaticFiles):
    """Los archivos de una pieza. El navegador pregunta siempre si han cambiado."""

    def file_response(self, *args, **kwargs) -> Response:
        respuesta = super().file_response(*args, **kwargs)
        # Los iconos se vuelven a pedir al dibujarlos: hacen falta aunque se corte la conexión.
        if Path(args[0]).name == "iconos.svg":
            respuesta.headers["Cache-Control"] = "private, max-age=3600"
            return respuesta
        respuesta.headers["Cache-Control"] = "private, no-cache"
        return respuesta


def crear_rutas(papeles: Mapping[str, Papel], caidas: Set[str]) -> APIRouter:
    """`papeles`: el que exige cada sección cargada. `caidas` puede crecer al arrancar."""
    rutas = APIRouter()
    plantilla = Template((PANEL / "nucleo/vistas/pagina.html").read_text(encoding="utf-8"))
    recursos = {
        pieza: _Recursos(directory=PANEL / pieza / "vistas")
        for pieza in ("comun", "nucleo", "acceso", *papeles)
        if (PANEL / pieza / "vistas").is_dir()
    }

    def visible(nombre: str, usuario: Usuario) -> bool:
        # De una sección que no ha cargado no se sabe el papel: solo la ve quien la arregla.
        return usuario.puede(papeles.get(nombre, Papel.ADMINISTRADOR))

    @rutas.get("/", include_in_schema=False)
    def inicio() -> Response:
        return RedirectResponse(INICIO, 303)

    @rutas.get(ENTRADA, include_in_schema=False)
    def entrar() -> Response:
        return FileResponse(PANEL / "acceso/vistas/entrar.html", media_type="text/html")

    @rutas.get("/recursos/{pieza}/{ruta:path}", include_in_schema=False)
    async def recurso(pieza: str, ruta: str, peticion: Request) -> Response:
        if pieza not in recursos:
            raise HTTPException(404, "No existe")
        if pieza in papeles and not peticion.state.usuario.puede(papeles[pieza]):
            raise HTTPException(403, "No tienes permiso para usar esta sección")
        return await recursos[pieza].get_response(ruta, peticion.scope)

    @rutas.get("/{nombre}", include_in_schema=False)
    def pagina(nombre: str, peticion: Request) -> Response:
        usuario = peticion.state.usuario
        conocidas = [n for n in PAGINAS if n in papeles or n in caidas]
        fallo, codigo, titulo = "", 200, "Página no encontrada"
        if nombre not in conocidas:
            fallo, codigo = "no-existe", 404
        else:
            titulo = PAGINAS[nombre].titulo
            if nombre in caidas:
                fallo, codigo = "no-disponible", 503
            elif not visible(nombre, usuario):
                fallo, codigo, titulo = "sin-permiso", 403, "Sin permiso"
        menu = [n for n in conocidas if visible(n, usuario)]
        return HTMLResponse(
            plantilla.substitute(
                titulo=escape(titulo),
                seccion=escape(nombre if not fallo else ""),
                fallo=fallo,
                papel=usuario.papel.value,
                papel_visible=usuario.papel.value.capitalize(),
                nombre=escape(usuario.nombre),
                inicial=escape(usuario.nombre[:1].upper()),
                menu="".join(_enlace(n, nombre) for n in menu),
                barra=_barra(menu, nombre),
            ),
            codigo,
        )

    return rutas
