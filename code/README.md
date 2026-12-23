# Código del laboratorio

El diseño está en [`especificacion/design.md`](../especificacion/design.md). Las órdenes se ejecutan desde esta carpeta (`code/`), en Linux.

Esta guía es para desarrollar. Para instalarlo en el servidor: [`despliegue/README.md`](despliegue/README.md).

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

Escucha solo en este ordenador, en el puerto 1884. El primer paso crea `.env` con contraseñas aleatorias; Git lo ignora. Si cambia `despliegue/broker/permisos.acl`, repítelo con `--renovar` y reinicia el broker.

## Simulador

Con el broker en marcha, en otra terminal:

```bash
set -a; . ./.env; set +a                  # Carga las variables en esta terminal
.venv/bin/python -m simulador movimiento  # Ctrl+C para parar
.venv/bin/python -m simulador movimiento --laboratorio  # Añade un sensor con CSI en bruto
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

`pruebas/test_interfaz.py` recorre las páginas en un navegador de verdad. Se descarga una sola vez, dentro del entorno virtual; sin él, esas pruebas se saltan:

```bash
PLAYWRIGHT_BROWSERS_PATH=0 .venv/bin/playwright install --only-shell chromium
mkdir -p /tmp/capturas
LAB_CAPTURAS=/tmp/capturas .venv/bin/pytest pruebas/test_interfaz.py   # Guarda una imagen de cada pantalla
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

## Captura

```bash
set -a; . ./.env; set +a
.venv/bin/python -m captura   # Ctrl+C para parar
```

Reparte el CSI de la placa de laboratorio a los demás módulos y graba en `$LAB_DIR_DATOS/captura.db` las sesiones que se piden desde el panel. Si se para durante una grabación, conserva lo recibido y la marca como interrumpida.

## Análisis

```bash
set -a; . ./.env; set +a
.venv/bin/python -m analisis   # Ctrl+C para parar
```

Calcula si hay movimiento a partir del CSI que reparte `captura` y publica cada paso del cálculo. Es experimental: no crea eventos.

Para repetir el cálculo sobre una sesión grabada, con el mismo código. Con una sesión de «habitación vacía» sirve para elegir `LAB_MOVIMIENTO_UMBRAL`:

```bash
.venv/bin/python -m analisis.sesion 1                # Número de la sesión
.venv/bin/python -m analisis.sesion 1 --umbral 0.08  # Probar otro umbral
```

## Panel

Primero crea una cuenta; pide la contraseña sin mostrarla:

```bash
set -a; . ./.env; set +a
.venv/bin/python -m panel.acceso crear admin --papel administrador
.venv/bin/python -m panel.acceso --help   # Cambiar la contraseña, desactivar, listar…
```

Después arráncalo. Funciona aunque el broker o los demás módulos estén parados; solo faltan los datos que dependen de ellos:

```bash
.venv/bin/python -m panel   # Ctrl+C para parar
```

Escucha solo en este ordenador. Ábrelo en http://127.0.0.1:8000 con esa dirección exacta: con `localhost` el panel rechaza la entrada, porque solo admite la de `LAB_PANEL_ORIGEN`.

| Página | Para qué | Quién |
|---|---|---|
| `/estado` | Qué pasa ahora en cada habitación | Todos |
| `/historico` | Movimientos anteriores y ratos sin datos | Todos |
| `/laboratorio` | De la señal a la conclusión, en directo | Administrador |
| `/sesiones` | Grabar, revisar y comparar | Administrador |
| `/configuracion` | Habitaciones y sensores | Administrador |
| `/salud` | Qué funciona y qué no | Administrador |

Las páginas están en `panel/<sección>/vistas`, y lo compartido en `panel/comun/vistas`. No hay que compilar nada: basta con recargar el navegador. Las letras, los iconos y uPlot están copiados ahí con sus licencias.

El resto de este apartado describe la API que usan las páginas. Para probar el acceso desde otra terminal, cambia la contraseña por la tuya:

```bash
curl -i http://127.0.0.1:8000/api/acceso/yo   # 401: hace falta iniciar sesión
curl -i http://127.0.0.1:8000/api/acceso/entrar -H 'Origin: http://127.0.0.1:8000' \
  --json '{"nombre": "admin", "contrasena": "Clave-Falsa"}'
```

### Habitaciones y sensores

Las rutas están bajo `/api/configuracion` y solo las puede usar un administrador:

| Petición | Para qué | Datos |
|---|---|---|
| `GET` | Ver habitaciones, sensores y no registrados (`null` si no se puede leer `eventos.db`) | |
| `POST /habitaciones` | Crear una habitación | `nombre` |
| `PATCH /habitaciones/<id>` | Cambiarla o desactivarla | `nombre`, `activa` |
| `POST /sensores` | Registrar un sensor | `id`, `nombre`, `uso` (`deteccion` o `laboratorio`), `antena` (`integrada` o `externa`) |
| `PATCH /sensores/<id>` | Cambiarlo o desactivarlo | `nombre`, `uso`, `antena`, `activo` |
| `PUT /sensores/<id>/asignacion` | Ponerlo en una habitación | `habitacion_id`; `trasladar: true` si ya está en otra |

Para probarlas con el panel en marcha, abre `.venv/bin/python` y pega esto:

```python
import getpass, httpx

panel = httpx.Client(base_url="http://127.0.0.1:8000", headers={"Origin": "http://127.0.0.1:8000"})
clave = getpass.getpass("Contraseña: ")
```

Escribe la contraseña y pega el resto. La cookie se copia a mano porque es solo para HTTPS:

```python
entrada = panel.post("/api/acceso/entrar", json={"nombre": "admin", "contrasena": clave})
panel.headers["Cookie"] = "__Host-sesion=" + entrada.cookies["__Host-sesion"]
panel.post("/api/configuracion/habitaciones", json={"nombre": "Salón"}).json()
panel.post(
    "/api/configuracion/sensores",
    json={"id": "sim-1", "nombre": "Mesa", "uso": "deteccion", "antena": "integrada"},
).json()
panel.put("/api/configuracion/sensores/sim-1/asignacion", json={"habitacion_id": 1}).json()
panel.get("/api/configuracion").json()
```

### Estado de la casa

La puede ver cualquier usuario:

| Petición | Para qué |
|---|---|
| `GET /api/estado` | Cada habitación con sensor: `movimiento`, `sin_movimiento`, `calibrando` o `sin_datos`, y desde cuándo |
| `GET /api/estado/vivo` | Lo mismo en un flujo continuo, cada vez que cambia |

Si `ingesta` se para, las habitaciones pasan a `sin_datos` a los 15 s: lo último guardado ya no es de fiar.

### Histórico

Lo puede ver cualquier usuario. Las rutas están bajo `/api/historico`:

| Petición | Para qué |
|---|---|
| `GET /habitaciones` | Habitaciones por las que se puede filtrar, incluidas las desactivadas |
| `GET /eventos` | Movimientos, del más reciente al más antiguo. Si hay más, se piden repitiendo `desde` y `hasta` con `siguiente` como `cursor` |
| `GET /huecos` | Intervalos sin datos o calibrando de cada habitación |

`desde` y `hasta` eligen el periodo en milisegundos UTC (las últimas 24 h si faltan) y `habitacion=<id>`, la habitación. En `/eventos`, `sin_asignar=true` deja solo los de sensores que no estaban en ninguna.

### Laboratorio en directo

Solo para administradores:

| Petición | Para qué |
|---|---|
| `GET /api/laboratorio` | Sensores conocidos, su estado y sus algoritmos |
| `GET /api/laboratorio/<sensor>/vivo` | Flujo continuo (*Server-Sent Events*) con lecturas, CSI y pasos de cada algoritmo |

### Sesiones

Solo para administradores. Consultarlas no necesita que `captura` esté en marcha; el resto sí. Las rutas están bajo `/api/sesiones`:

| Petición | Para qué |
|---|---|
| `GET` | Sesiones y estado de la grabación. `?etiqueta=1&etiqueta=2` deja solo las que tienen ambas; `?carpeta=1`, las de esa carpeta, y `?sin_carpeta=true`, las que no están en ninguna |
| `GET /etiquetas` | Etiquetas que ya existen |
| `GET /carpetas` | Carpetas, con cuántas sesiones tiene cada una |
| `POST /carpetas` | Crear una carpeta (`nombre`) |
| `PUT /carpetas/<id>` | Cambiarle el nombre |
| `DELETE /carpetas/<id>` | Eliminarla. Sus sesiones se conservan |
| `POST /carpetas/organizar` | Meter `sesiones` en las carpetas `anadir` y sacarlas de `quitar` |
| `GET /grabacion` | Si se puede grabar y qué se está grabando |
| `GET /<id>` | Configuración y recuento de datos recibidos y perdidos |
| `GET /<id>/linea?sensor=<sensor>` | Lecturas y resultados en orden. `desde` y `hasta` eligen un tramo |
| `GET /<id>/instante?sensor=<sensor>&instante=<ms>` | Todos los valores de un momento |
| `GET /comparar?a=<id>&b=<id>` | Diferencias entre dos sesiones |
| `POST` | Empezar a grabar |
| `POST /<id>/detener` | Terminar la grabación |
| `PUT /<id>` | Corregir el nombre, las notas y las etiquetas |
| `DELETE /<id>` | Eliminarla con todos sus datos |

### Salud del sistema

Solo para administradores: `GET /api/salud` dice si funcionan el broker, cada módulo y cada sensor, cuándo dieron señal por última vez y qué deja de funcionar si un módulo se cae. El simulador solo aparece mientras está en marcha.
