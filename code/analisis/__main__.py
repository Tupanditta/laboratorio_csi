"""Arranque del servicio: python -m analisis"""

import logging
import signal
import sys
import threading

from analisis import VERSION
from analisis.config import ErrorDeConfiguracion, leer
from analisis.servicio import Servicio


def main() -> int:
    logging.basicConfig(
        stream=sys.stdout, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    registro = logging.getLogger("analisis")
    parar = threading.Event()
    for senal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(senal, lambda *_: parar.set())
    try:
        config = leer()
        servicio = Servicio(config)
    except ErrorDeConfiguracion as error:
        registro.error("No se puede arrancar: %s", error)
        return 1
    registro.info("Análisis %s en marcha con: %s", VERSION, ", ".join(config.algoritmos))
    servicio.ejecutar(parar)
    registro.info("Análisis detenido")
    return 0


if __name__ == "__main__":
    sys.exit(main())
