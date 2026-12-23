"""Copia diaria de las bases de datos: python -m despliegue.copias <datos> <copias>

Usa el mecanismo de copia de SQLite, así que no hay que parar nada. Deja una carpeta
por día y conserva las últimas (design.md, sección 11).
"""

import argparse
import shutil
import sqlite3
import sys
from contextlib import closing
from datetime import date
from pathlib import Path

CONSERVAR = 7
EXCLUIDAS = {"captura.db"}  # Por su tamaño.
SIN_TERMINAR = ".sin-terminar"


def _copiar(origen: Path, destino: Path) -> None:
    with (
        closing(sqlite3.connect(f"{origen.resolve().as_uri()}?mode=ro", uri=True)) as original,
        closing(sqlite3.connect(destino)) as copia,
    ):
        original.execute("PRAGMA busy_timeout = 5000")
        original.backup(copia)
        copia.execute("PRAGMA journal_mode = DELETE")  # Un solo archivo, sin auxiliares.
        if (resultado := copia.execute("PRAGMA integrity_check").fetchone()[0]) != "ok":
            raise sqlite3.DatabaseError(f"la copia no es correcta: {resultado}")


def _es_copia(carpeta: Path) -> bool:
    try:
        return date.fromisoformat(carpeta.name).isoformat() == carpeta.name and carpeta.is_dir()
    except ValueError:
        return False


def copiar(datos: Path, copias: Path, hoy: date, conservar: int = CONSERVAR) -> list[str]:
    """Copia todas las bases y devuelve los fallos. Una base que falla no impide las demás."""
    bases = sorted(b for b in datos.glob("*.db") if b.name not in EXCLUIDAS)
    if not bases:
        return [f"no hay ninguna base de datos en {datos}"]
    provisional, dia = copias / SIN_TERMINAR, copias / hoy.isoformat()
    shutil.rmtree(provisional, ignore_errors=True)
    provisional.mkdir(parents=True, mode=0o700)
    dia.mkdir(exist_ok=True, mode=0o700)
    fallos = []
    for base in bases:
        try:
            _copiar(base, provisional / base.name)
            # Si hoy ya había una copia buena, solo se sustituye por otra buena.
            (provisional / base.name).replace(dia / base.name)
        except (sqlite3.Error, OSError) as error:
            fallos.append(f"{base.name}: {error}")
    shutil.rmtree(provisional, ignore_errors=True)
    if not fallos:  # Con fallos no se borra nada: lo antiguo puede hacer falta.
        for antigua in sorted(c for c in copias.iterdir() if _es_copia(c))[:-conservar]:
            shutil.rmtree(antigua)
    return fallos


def main(argumentos: list[str] | None = None) -> int:
    opciones = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    opciones.add_argument("datos", type=Path)
    opciones.add_argument("copias", type=Path)
    elegido = opciones.parse_args(argumentos)
    try:
        fallos = copiar(elegido.datos, elegido.copias, date.today())
    except OSError as error:
        fallos = [str(error)]
    for fallo in fallos:
        print(f"Error: {fallo}", file=sys.stderr)
    if not fallos:
        print(f"Copia hecha en {elegido.copias}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
