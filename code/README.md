# Código del laboratorio

El diseño está en [`especificacion/design.md`](../especificacion/design.md). Las órdenes se ejecutan desde esta carpeta (`code/`), en Linux.

## Preparar el entorno

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
sudo apt install mosquitto mosquitto-clients
```

## Broker local

```bash
.venv/bin/python despliegue/broker/preparar_local.py   # Solo la primera vez
mosquitto -c .local/broker/mosquitto.conf
```

Escucha solo en este ordenador, en el puerto 1884. El primer paso crea `.env` con contraseñas aleatorias; Git lo ignora.

## Pruebas y estilo

```bash
.venv/bin/pytest -m "not integracion"   # Rápidas, sin broker
.venv/bin/pytest -m integracion         # Arrancan su propio broker
.venv/bin/ruff check . && .venv/bin/ruff format --check .
```
