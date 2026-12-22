"""Busca importaciones que rompen el aislamiento entre módulos (RES-13 y RES-24)."""

import ast
import re
from pathlib import Path

COMPARTIDO = "contratos"
IGNORADAS = {"pruebas", "despliegue", "firmware"}


# Lo que carga un archivo de una página: `import … from "ruta"` e `import("ruta")`.
_JS = re.compile(r"""(?:\bfrom|\bimport)\s*\(?\s*["'`]([^"'`\s]+)["'`]""")


def _paquetes(carpeta: Path) -> set[str]:
    return {
        p.name
        for p in carpeta.iterdir()
        if p.is_dir() and not p.name.startswith((".", "__")) and p.name not in IGNORADAS
    }


def _importados(archivo: Path, raiz: Path) -> set[tuple[str, ...]]:
    """Rutas completas de lo que importa un archivo, con las relativas ya resueltas."""
    paquete = archivo.relative_to(raiz).parent.parts
    rutas = set()
    for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            rutas |= {tuple(alias.name.split(".")) for alias in nodo.names}
        elif isinstance(nodo, ast.ImportFrom):
            base = paquete[: len(paquete) - nodo.level + 1] if nodo.level else ()
            base += tuple(nodo.module.split(".")) if nodo.module else ()
            rutas |= {(*base, alias.name) for alias in nodo.names}
    return rutas


def infracciones(raiz: Path) -> list[str]:
    modulos = _paquetes(raiz)
    secciones = _paquetes(raiz / "panel") if (raiz / "panel").is_dir() else set()
    errores = []
    for modulo in sorted(modulos):
        for archivo in sorted((raiz / modulo).rglob("*.py")):
            partes = archivo.relative_to(raiz).parts
            for ruta in sorted(_importados(archivo, raiz)):
                destino = ruta[0]
                if destino in modulos - {modulo, COMPARTIDO}:
                    errores.append(f"{'/'.join(partes)} importa el módulo {destino}")
                # Dentro del panel: `nucleo` carga las secciones; el resto solo usa `comun`.
                if modulo == destino == "panel" and len(partes) > 2 and len(ruta) > 1:
                    origen, seccion = partes[1], ruta[1]
                    if origen != "nucleo" and seccion in secciones - {origen, "comun"}:
                        errores.append(f"{'/'.join(partes)} importa la sección {seccion}")
    return errores


def infracciones_paginas(raiz: Path) -> list[str]:
    """El código de una página solo usa el suyo y el de `comun`, y nada de fuera (RES-31)."""
    errores = []
    for archivo in sorted((raiz / "panel").glob("*/vistas/**/*.js")):
        partes = archivo.relative_to(raiz / "panel").parts
        pieza = partes[0]
        for ruta in _JS.findall(archivo.read_text(encoding="utf-8")):
            nombre = "/".join(partes)
            if not ruta.startswith(("./", "../")):
                errores.append(f"{nombre} carga {ruta}")
                continue
            # Se sirven como /recursos/<pieza>/…, sin la carpeta `vistas`.
            destino = Path(pieza, *partes[2:]).parent
            for paso in ruta.split("/"):
                destino = destino.parent if paso == ".." else destino / paso
            if pieza != "nucleo" and destino.parts[0] not in (pieza, "comun"):
                errores.append(f"{nombre} usa la sección {destino.parts[0]}")
    return errores
