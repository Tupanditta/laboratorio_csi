"""Arranque del servicio: python -m panel"""

import logging
import sys

import uvicorn

from panel import VERSION
from panel.config import ErrorDeConfiguracion, leer
from panel.nucleo.aplicacion import crear


def main() -> int:
    logging.basicConfig(
        stream=sys.stdout, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    registro = logging.getLogger("panel")
    try:
        config = leer()
    except ErrorDeConfiguracion as error:
        registro.error("No se puede arrancar: %s", error)
        return 1
    registro.info("Panel %s en %s", VERSION, config.origen)
    # Solo escucha en este ordenador: a los demás dispositivos llega por Tailscale (RES-26).
    uvicorn.run(
        crear(config),
        host="127.0.0.1",
        port=config.puerto,
        proxy_headers=False,  # La dirección de origen la interpreta `acceso`.
        server_header=False,
        access_log=False,
        log_config=None,
        timeout_graceful_shutdown=2,  # Los flujos en vivo no terminan solos.
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
