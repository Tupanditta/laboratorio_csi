"""Línea de órdenes: python -m simulador <escenario>"""

import argparse
import signal
import sys

from simulador.conexion import ErrorDeBroker
from simulador.config import ErrorDeConfiguracion, leer
from simulador.ejecutor import ejecutar
from simulador.escenarios import ESCENARIOS, LABORATORIO

MAX_SENSORES = 2  # Los que tienen permiso en despliegue/broker/permisos.acl.


def _positivo(texto: str) -> float:
    valor = float(texto)
    if not 0 < valor < float("inf"):
        raise argparse.ArgumentTypeError("debe ser mayor que 0")
    return valor


def _opciones() -> argparse.ArgumentParser:
    lista = "\n".join(f"  {n:<12} {(f.__doc__ or '').strip()}" for n, f in ESCENARIOS.items())
    opciones = argparse.ArgumentParser(
        prog="python -m simulador",
        description="Imita a los sensores para probar el servidor sin placas.",
        epilog=f"escenarios:\n{lista}",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    opciones.add_argument("escenario", choices=ESCENARIOS)
    opciones.add_argument(
        "--sensores",
        type=int,
        choices=range(MAX_SENSORES + 1),
        default=2,
        help="sensores de detección (2 por defecto)",
    )
    opciones.add_argument(
        "--laboratorio",
        action="store_true",
        help=f"añade {LABORATORIO}, que envía CSI en bruto desde la habitación de sim-1",
    )
    opciones.add_argument(
        "--duracion", type=_positivo, metavar="S", help="segundos simulados (sin fin por defecto)"
    )
    opciones.add_argument("--semilla", type=int, default=1, help="misma semilla, mismos mensajes")
    opciones.add_argument(
        "--velocidad",
        type=_positivo,
        default=1,
        metavar="N",
        help="2 va al doble de rápido; con «desconexion» usa 1, o la placa vuelve antes de "
        "que el broker note el apagón",
    )
    return opciones


def main() -> int:
    analizador = _opciones()
    opciones = analizador.parse_args()
    signal.signal(signal.SIGTERM, signal.default_int_handler)  # Se cierra igual que con Ctrl+C.
    sensores = [f"sim-{n}" for n in range(1, opciones.sensores + 1)]
    if opciones.laboratorio:
        sensores.append(LABORATORIO)
    if not sensores:
        analizador.error("con --sensores 0 hace falta --laboratorio")
    try:
        config = leer()
        print(
            f"Simulando «{opciones.escenario}» con {', '.join(sensores)} "
            f"(semilla {opciones.semilla}). Ctrl+C para parar.",
            flush=True,
        )
        ejecutar(
            config,
            opciones.escenario,
            sensores,
            opciones.semilla,
            opciones.duracion,
            opciones.velocidad,
            mostrar=lambda texto: print(texto, flush=True),
        )
    except KeyboardInterrupt:
        pass
    except (ErrorDeConfiguracion, ErrorDeBroker) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print("Simulación terminada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
