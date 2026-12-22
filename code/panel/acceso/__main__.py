"""Gestión de cuentas: python -m panel.acceso <orden>"""

import argparse
import sys
from collections.abc import Callable
from getpass import getpass

from panel.acceso.datos import (
    AccesoNoDisponible,
    Almacen,
    CuentaDesconocida,
    NombreRepetido,
    UltimoAdministrador,
)
from panel.acceso.logica import Acceso, DatoNoValido, defectos
from panel.comun.seccion import Papel
from panel.config import ErrorDeConfiguracion, leer_datos


def _opciones() -> argparse.ArgumentParser:
    opciones = argparse.ArgumentParser(
        prog="python -m panel.acceso", description="Gestiona las cuentas del panel."
    )
    ordenes = opciones.add_subparsers(dest="orden", required=True, metavar="orden")
    for orden, ayuda in (
        ("crear", "crea una cuenta"),
        ("contrasena", "cambia la contraseña y cierra las sesiones de la cuenta"),
        ("desactivar", "impide entrar y cierra las sesiones de la cuenta"),
        ("activar", "vuelve a permitir la entrada"),
    ):
        # La contraseña no se admite como argumento: quedaría en el historial (CU-14).
        ordenes.add_parser(orden, help=ayuda).add_argument("nombre")
    ordenes.choices["crear"].add_argument("--papel", type=Papel, choices=list(Papel), required=True)
    ordenes.add_parser("listar", help="muestra las cuentas")
    return opciones


def pedir_contrasena(pedir: Callable[[str], str]) -> str:
    while True:
        contrasena = pedir("Contraseña: ")
        if faltan := defectos(contrasena):
            print(f"No es válida. Debe {', '.join(faltan)}.")
        elif pedir("Repítela: ") != contrasena:
            print("No coinciden.")
        else:
            return contrasena


def ejecutar(acceso: Acceso, argumentos: argparse.Namespace, pedir: Callable[[str], str]) -> None:
    match argumentos.orden:
        case "crear":
            acceso.comprobar_nombre(argumentos.nombre)
            if acceso.existe(argumentos.nombre):  # Antes de hacer escribir la contraseña.
                raise NombreRepetido(argumentos.nombre)
            acceso.crear_cuenta(argumentos.nombre, argumentos.papel, pedir_contrasena(pedir))
            print(f"Cuenta «{argumentos.nombre}» creada como {argumentos.papel}.")
        case "contrasena":
            if not acceso.existe(argumentos.nombre):
                raise CuentaDesconocida(argumentos.nombre)
            acceso.cambiar_contrasena(argumentos.nombre, pedir_contrasena(pedir))
            print("Contraseña cambiada. Se han cerrado sus sesiones.")
        case "desactivar":
            acceso.desactivar(argumentos.nombre)
            print("Cuenta desactivada. Se han cerrado sus sesiones.")
        case "activar":
            acceso.activar(argumentos.nombre)
            print("Cuenta activada.")
        case "listar":
            for usuario, _, activa in acceso.cuentas():
                print(f"{usuario.nombre:<32} {usuario.papel:<14} {'' if activa else 'desactivada'}")


def main(argumentos: list[str] | None = None, pedir: Callable[[str], str] = getpass) -> int:
    opciones = _opciones().parse_args(argumentos)
    try:
        ejecutar(Acceso(Almacen(leer_datos() / "acceso.db")), opciones, pedir)
    except NombreRepetido:
        error = "Ya existe una cuenta con ese nombre"
    except CuentaDesconocida:
        error = "No existe ninguna cuenta con ese nombre"
    except UltimoAdministrador:
        error = "Es el único administrador activo: crea o activa otro antes"
    except AccesoNoDisponible as fallo:
        error = f"No se puede usar la base de datos ({fallo})"
    except (DatoNoValido, ErrorDeConfiguracion) as fallo:
        error = str(fallo)
    except (KeyboardInterrupt, EOFError):
        error = "Cancelado, no se ha cambiado nada"
    else:
        return 0
    print(f"Error: {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
