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

## Simulador

Con el broker en marcha, en otra terminal:

```bash
set -a; . ./.env; set +a                  # Carga las variables en esta terminal
.venv/bin/python -m simulador movimiento  # Ctrl+C para parar
.venv/bin/python -m simulador --help      # Escenarios y opciones
```

Para ver los mensajes que pasan por el broker, en una tercera terminal:

```bash
set -a; . ./.env; set +a
mosquitto_sub -h "$LAB_MQTT_HOST" -p "$LAB_MQTT_PUERTO" -u ingesta -P "$LAB_MQTT_CLAVE_INGESTA" -t 'lab/#' -v
```

## Pruebas y estilo

```bash
.venv/bin/pytest -m "not integracion"   # Rápidas, sin broker
.venv/bin/pytest -m integracion         # Arrancan su propio broker
.venv/bin/ruff check . && .venv/bin/ruff format --check .
```

## Ingesta

Con el broker en marcha:

```bash
set -a; . ./.env; set +a
.venv/bin/python -m ingesta   # Ctrl+C para parar
```

Guarda en `$LAB_DIR_DATOS/eventos.db`. Para ver los últimos eventos, con la ingesta en marcha o parada:

```bash
.venv/bin/python -m sqlite3 "$LAB_DIR_DATOS/eventos.db" \
  "SELECT sensor_id, datetime(inicio/1000, 'unixepoch', 'localtime'), (fin-inicio)/1000.0, motivo_cierre FROM evento_movimiento ORDER BY inicio DESC LIMIT 10"
```

## Panel

De momento solo ofrece la API, sin páginas. Primero crea una cuenta; pide la contraseña sin mostrarla:

```bash
set -a; . ./.env; set +a
.venv/bin/python -m panel.acceso crear admin --papel administrador
.venv/bin/python -m panel.acceso --help   # Cambiar la contraseña, desactivar, listar…
```

Después arráncalo. No necesita el broker ni la ingesta:

```bash
.venv/bin/python -m panel   # Ctrl+C para parar
```

Escucha solo en este ordenador, en http://127.0.0.1:8000. Para probar el acceso desde otra terminal, cambia la contraseña por la tuya:

```bash
curl -i http://127.0.0.1:8000/api/acceso/yo   # 401: hace falta iniciar sesión
curl -i http://127.0.0.1:8000/api/acceso/entrar -H 'Origin: http://127.0.0.1:8000' \
  --json '{"nombre": "admin", "contrasena": "Clave-Falsa"}'
```
