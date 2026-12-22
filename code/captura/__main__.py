"""Arranque del servicio: python -m captura"""

import logging
import signal
import sqlite3
import sys
import threading

from captura import VERSION
from captura.config import ErrorDeConfiguracion, leer
from captura.datos import ErrorDeEsquema
from captura.servicio import Servicio


def main() -> int:
    logging.basicConfig(
        stream=sys.stdout, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    registro = logging.getLogger("captura")
    parar = threading.Event()
    for senal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(senal, lambda *_: parar.set())
    try:
        config = leer()
        servicio = Servicio(config)
    except (ErrorDeConfiguracion, ErrorDeEsquema, sqlite3.Error, OSError) as error:
        registro.error("No se puede arrancar: %s", error)
        return 1
    registro.info("Captura %s en marcha. Guarda en %s", VERSION, config.base)
    servicio.ejecutar(parar)
    registro.info("Captura detenida")
    return 0


if __name__ == "__main__":
    sys.exit(main())
