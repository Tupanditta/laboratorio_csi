# Base de datos

Modelo de datos en SQLite (RES-11). Los bloques SQL definen el esquema de referencia.

## 1. Organización

Hay un archivo por módulo escritor (RES-14), no una base única. Así, un bloqueo, una corrupción o una migración fallida afecta solo a los datos de ese módulo.

| Archivo | Escribe | Leen | Contenido | Versión |
|---|---|---|---|---|
| `casa.db` | `panel` (sección `configuracion`) | `panel` | Habitaciones, sensores y asignaciones | 0.2.0 |
| `acceso.db` | `panel` (sección `acceso`) | `panel` (sección `acceso`) | Cuentas, sesiones e intentos fallidos | 0.2.0 |
| `eventos.db` | `ingesta` | `panel` | Estado actual y eventos | 0.2.0 |
| `captura.db` | `captura` | `panel`, scripts de análisis | Sesiones etiquetadas: lecturas, CSI en bruto y resultados | 0.3.0 |
| `analisis.db` | `analisis` | `panel` | Resultados de los algoritmos | 1.1.0 |
| `alertas.db` | `alertas` | `panel` | Alertas y su envío | 1.3.0 |

**Coste de esta decisión:** SQLite no admite claves foráneas entre archivos. Las referencias cruzadas se marcan como *referencia lógica*, y quien las lee debe tolerar que el dato no exista.

`acceso.db` está separado de `casa.db` para que las credenciales no estén en un archivo que leen otras secciones, y para que un fallo en la configuración no impida entrar al panel.

`ingesta` no lee `casa.db`: guarda cada evento con el identificador del sensor. La habitación se obtiene al consultar, según la asignación vigente cuando empezó el evento. Por eso un error en la configuración no impide registrar eventos.

## 2. Convenciones

- **Instantes:** `INTEGER`, milisegundos desde 1970 en UTC. El panel los convierte a hora local.
- **Hora de referencia:** la pone el servidor al recibir el mensaje, porque los de ESPectre no llevan hora.
- **Booleanos:** `INTEGER` 0 o 1. `NULL` significa «desconocido», nunca «no».
- **Conexión:** `journal_mode = WAL`, `foreign_keys = ON` y `busy_timeout = 5000`.
- **Versión del esquema:** `PRAGMA user_version`, independiente en cada archivo.
- **Copias de seguridad:** con el mecanismo de copia de SQLite. Copiar solo el `.db` en caliente puede perder lo que aún está en el WAL.

## 3. Origen de los datos

Cada sensor de detección usa `lab/sensores/<sensor_id>` como prefijo de ESPHome. Los temas siguen el formato por defecto de ESPHome y las entidades de ESPectre:

| Tema (tras el prefijo) | Valor | Efecto en `eventos.db` |
|---|---|---|
| `/status` | `online` / `offline` | `estado_sensor.conectado` y `evento_sensor` |
| `/binary_sensor/motion/state` | `ON` / `OFF` | `estado_sensor.movimiento`; abre o cierra `evento_movimiento` |
| `/binary_sensor/calibrating/state` | `ON` / `OFF` | `estado_sensor.calibrando` y `evento_sensor` |
| `/sensor/movement/state` | 0 a 1, cada 250 ms por defecto | `estado_sensor.puntuacion` y los agregados del evento abierto |
| `/number/threshold/state` | 0 a 1 | Ninguno: se reenvía como mensaje interno para el laboratorio y las sesiones |

> `[por verificar con la placa]`: los nombres finales de los temas y qué se publica cuando `motion` pasa a «desconocido». Hasta entonces, el simulador usa esta tabla.

**Configuración necesaria en ESPHome:** quitar `api:` o poner `reboot_timeout: 0s`, porque si no la placa se reinicia cada 15 minutos. También se desactiva el descubrimiento de Home Assistant (`discovery: false`).

Los temas internos (`lab/v1/…`) y el formato del CSI en bruto se fijarán en [`design.md`](design.md) `[por definir]`.

## 4. `casa.db`

```sql
CREATE TABLE habitacion (
    id         INTEGER PRIMARY KEY,
    nombre     TEXT    NOT NULL UNIQUE,
    activa     INTEGER NOT NULL DEFAULT 1 CHECK (activa IN (0, 1)),
    -- Rectángulo en el plano, en % del ancho y alto (1.2.0). NULL = sin colocar.
    plano_x     REAL CHECK (plano_x BETWEEN 0 AND 100),
    plano_y     REAL CHECK (plano_y BETWEEN 0 AND 100),
    plano_ancho REAL CHECK (plano_ancho > 0 AND plano_ancho <= 100),
    plano_alto  REAL CHECK (plano_alto > 0 AND plano_alto <= 100)
);

CREATE TABLE sensor (
    id        TEXT    PRIMARY KEY,  -- El <sensor_id> del tema MQTT, p. ej. 'c6-1'
    nombre    TEXT    NOT NULL,
    uso       TEXT    NOT NULL CHECK (uso IN ('deteccion', 'laboratorio')),
    antena    TEXT    NOT NULL CHECK (antena IN ('integrada', 'externa')),
    activo    INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    creado_en INTEGER NOT NULL
);

CREATE TABLE asignacion (
    id            INTEGER PRIMARY KEY,
    sensor_id     TEXT    NOT NULL REFERENCES sensor (id),
    habitacion_id INTEGER NOT NULL REFERENCES habitacion (id),
    desde         INTEGER NOT NULL,
    hasta         INTEGER,          -- NULL = vigente
    CHECK (hasta IS NULL OR hasta > desde)
);
-- Un sensor solo puede estar en una habitación a la vez.
CREATE UNIQUE INDEX ux_asignacion_vigente ON asignacion (sensor_id) WHERE hasta IS NULL;
CREATE INDEX ix_asignacion_habitacion ON asignacion (habitacion_id, desde);
```

- Las habitaciones y los sensores no se borran: se desactivan, para no perder el sentido del histórico.
- Mover un sensor cierra su asignación y crea otra en la misma transacción.

## 5. `eventos.db`

```sql
-- Una fila por sensor: último estado conocido.
CREATE TABLE estado_sensor (
    sensor_id      TEXT    PRIMARY KEY,  -- Referencia lógica a casa.sensor
    conectado      INTEGER NOT NULL CHECK (conectado IN (0, 1)),
    calibrando     INTEGER CHECK (calibrando IN (0, 1)),
    movimiento     INTEGER CHECK (movimiento IN (0, 1)),
    puntuacion     REAL    CHECK (puntuacion BETWEEN 0 AND 1),
    actualizado_en INTEGER NOT NULL
);

CREATE TABLE evento_movimiento (
    id               TEXT    PRIMARY KEY,  -- UUID: otras bases lo referencian
    sensor_id        TEXT    NOT NULL,     -- Referencia lógica a casa.sensor
    inicio           INTEGER NOT NULL,
    inicio_estimado  INTEGER NOT NULL DEFAULT 0 CHECK (inicio_estimado IN (0, 1)),
    fin              INTEGER,              -- NULL = en curso
    motivo_cierre    TEXT CHECK (motivo_cierre IN
                         ('normal', 'sin_conexion', 'calibracion', 'recuperacion')),
    puntuacion_media REAL CHECK (puntuacion_media BETWEEN 0 AND 1),
    puntuacion_max   REAL CHECK (puntuacion_max BETWEEN 0 AND 1),
    algoritmo        TEXT,                 -- Algoritmo de ESPectre; NULL = desconocido
    CHECK (fin IS NULL OR fin >= inicio),
    CHECK ((fin IS NULL) = (motivo_cierre IS NULL))
);
-- Un sensor solo puede tener un evento en curso.
CREATE UNIQUE INDEX ux_evento_en_curso ON evento_movimiento (sensor_id) WHERE fin IS NULL;
CREATE INDEX ix_evento_sensor_inicio ON evento_movimiento (sensor_id, inicio);
CREATE INDEX ix_evento_inicio ON evento_movimiento (inicio);

CREATE TABLE evento_sensor (
    id        INTEGER PRIMARY KEY,
    sensor_id TEXT    NOT NULL,            -- Referencia lógica a casa.sensor
    tipo      TEXT    NOT NULL CHECK (tipo IN
                  ('conectado', 'desconectado', 'calibracion_inicio', 'calibracion_fin')),
    instante  INTEGER NOT NULL
);
CREATE INDEX ix_evento_sensor_instante ON evento_sensor (sensor_id, instante);
```

- **Puntuación:** no se guarda cada valor, salvo en una sesión (serían unas 690 000 filas al día con dos sensores). Se guardan la media y el máximo del evento, y `estado_sensor` se actualiza como mucho una vez por segundo.
- **Algoritmo:** se anota porque las puntuaciones de `lightweight` y `high_accuracy` usan escalas distintas y no se pueden comparar.
- **Desconexión o calibración:** se cierra el evento en curso con su motivo y `movimiento` pasa a `NULL`.
- **Sin lecturas o `ingesta` parada:** si un sensor conectado deja de enviar lecturas, o `ingesta` ha estado parada 10 s o más, se registra `desconectado` en `evento_sensor`, y `conectado` al volver los datos.
- **Pérdida del broker:** `ingesta` trata a todos los sensores como desconectados hasta volver a recibir su estado.
- **Mensajes retenidos:** al reconectar, el broker reenvía el último valor, que puede ser antiguo. Se aplica así:

| Valor retenido | ¿Hay evento en curso? | Resultado |
|---|---|---|
| `ON` | Sí | Continúa el mismo evento |
| `ON` | No | Abre un evento con `inicio_estimado = 1` |
| `OFF` | Sí | Lo cierra con motivo `recuperacion` |
| `OFF` | No | Solo actualiza el estado |

  Si el sensor está `offline`, su valor retenido de movimiento se ignora.

## 6. `captura.db` (0.3.0)

Una **sesión** es un periodo en el que se guarda todo: lecturas, CSI en bruto si hay sensor de laboratorio, y resultados de los algoritmos.

```sql
CREATE TABLE sesion (
    id     INTEGER PRIMARY KEY,
    nombre TEXT    NOT NULL,
    notas  TEXT,
    inicio INTEGER NOT NULL,
    fin    INTEGER,
    estado TEXT    NOT NULL CHECK (estado IN ('en_curso', 'completa', 'interrumpida')),
    CHECK (fin IS NULL OR fin >= inicio),
    CHECK ((estado = 'en_curso') = (fin IS NULL))
);
-- Solo se graba una sesión a la vez.
CREATE UNIQUE INDEX ux_sesion_en_curso ON sesion (estado) WHERE estado = 'en_curso';

CREATE TABLE etiqueta (
    id     INTEGER PRIMARY KEY,
    nombre TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    tipo   TEXT    NOT NULL CHECK (tipo IN ('situacion', 'configuracion'))
);

CREATE TABLE sesion_etiqueta (
    sesion_id   INTEGER NOT NULL REFERENCES sesion (id) ON DELETE CASCADE,
    etiqueta_id INTEGER NOT NULL REFERENCES etiqueta (id),
    PRIMARY KEY (sesion_id, etiqueta_id)
);
CREATE INDEX ix_sesion_etiqueta ON sesion_etiqueta (etiqueta_id);

CREATE TABLE carpeta (
    id     INTEGER PRIMARY KEY,
    nombre TEXT    NOT NULL UNIQUE COLLATE NOCASE
);

-- Una sesión puede estar en varias carpetas, o en ninguna.
CREATE TABLE sesion_carpeta (
    carpeta_id INTEGER NOT NULL REFERENCES carpeta (id) ON DELETE CASCADE,
    sesion_id  INTEGER NOT NULL REFERENCES sesion (id) ON DELETE CASCADE,
    PRIMARY KEY (carpeta_id, sesion_id)
);
CREATE INDEX ix_sesion_carpeta ON sesion_carpeta (sesion_id);

-- Copia de la configuración de cada sensor al empezar la sesión.
CREATE TABLE sesion_sensor (
    sesion_id   INTEGER NOT NULL REFERENCES sesion (id) ON DELETE CASCADE,
    sensor_id   TEXT    NOT NULL,          -- Referencia lógica a casa.sensor
    habitacion  TEXT,                      -- Nombre en ese momento
    antena      TEXT    NOT NULL CHECK (antena IN ('integrada', 'externa')),
    modo        TEXT    NOT NULL CHECK (modo IN ('router', 'placa_placa')),
    distancia_m REAL    CHECK (distancia_m > 0),
    PRIMARY KEY (sesion_id, sensor_id)
);

-- Copia de los parámetros de cada algoritmo activo durante la sesión.
CREATE TABLE sesion_algoritmo (
    id         INTEGER PRIMARY KEY,
    sesion_id  INTEGER NOT NULL REFERENCES sesion (id) ON DELETE CASCADE,
    nombre     TEXT    NOT NULL,           -- 'espectre', 'movimiento', 'intensidad'...
    version    TEXT    NOT NULL,
    parametros TEXT    NOT NULL CHECK (json_valid(parametros)),
    UNIQUE (sesion_id, nombre, version, parametros)
);

CREATE TABLE lectura (                     -- Unas 4 por segundo y sensor
    sesion_id  INTEGER NOT NULL,
    sensor_id  TEXT    NOT NULL,
    secuencia  INTEGER NOT NULL,           -- La asigna `ingesta`: un hueco es una lectura perdida en el servidor
    instante   INTEGER NOT NULL,
    puntuacion REAL    CHECK (puntuacion BETWEEN 0 AND 1),
    umbral     REAL    CHECK (umbral BETWEEN 0 AND 1),
    movimiento INTEGER CHECK (movimiento IN (0, 1)),
    PRIMARY KEY (sesion_id, sensor_id, secuencia),
    FOREIGN KEY (sesion_id, sensor_id)
        REFERENCES sesion_sensor (sesion_id, sensor_id) ON DELETE CASCADE
);

CREATE TABLE lote_csi (                    -- Unos 4 por segundo: tal como llegan
    sesion_id    INTEGER NOT NULL,
    sensor_id    TEXT    NOT NULL,
    secuencia    INTEGER NOT NULL,         -- Los huecos indican lotes perdidos
    recibido_en  INTEGER NOT NULL,
    num_paquetes INTEGER NOT NULL CHECK (num_paquetes > 0),
    formato      INTEGER NOT NULL,         -- Versión del formato binario
    datos        BLOB    NOT NULL,
    PRIMARY KEY (sesion_id, sensor_id, secuencia),
    FOREIGN KEY (sesion_id, sensor_id)
        REFERENCES sesion_sensor (sesion_id, sensor_id) ON DELETE CASCADE
);

CREATE TABLE resultado (                   -- Una fila por traza recibida
    id           INTEGER PRIMARY KEY,
    algoritmo_id INTEGER NOT NULL REFERENCES sesion_algoritmo (id) ON DELETE CASCADE,
    sensor_id    TEXT,                     -- NULL si usa varios sensores
    instante     INTEGER NOT NULL,
    conclusion   TEXT    NOT NULL,         -- P. ej. 'movimiento', 'sin_movimiento'
    pasos        TEXT    NOT NULL CHECK (json_valid(pasos))  -- Valores intermedios, en orden
);
CREATE INDEX ix_resultado ON resultado (algoritmo_id, instante);
```

- **Etiquetas:** toda sesión lleva al menos una de tipo `situacion` («habitación vacía», «una persona andando»). Las de tipo `configuracion` («antena externa», «placa junto a la ventana») son opcionales. `captura` comprueba esta regla antes de grabar.
- **Carpetas:** agrupan sesiones para encontrarlas. Son solo organización: borrar una carpeta no borra sus sesiones, y puede haber carpetas sin ninguna. Se añadieron en la versión 2 del esquema.
- **Una situación por sesión:** si cambia la situación, se graba otra sesión. Así, la etiqueta es válida para todos sus datos y sirve para medir los aciertos de un algoritmo.
- **Configuración copiada:** la antena, la habitación y los parámetros pueden cambiar después, así que la sesión guarda los que tenía. Si un parámetro cambia durante la grabación, se añade otra fila en `sesion_algoritmo`.
- **`pasos` en JSON:** cada algoritmo tiene pasos distintos, y así añadir uno no obliga a cambiar el esquema.
- **Tamaño estimado del CSI:** unos 46 MB por hora, suponiendo 100 paquetes/s y 128 bytes por paquete. Las lecturas y los resultados se suman aparte. Se recalculará con la primera sesión real.
- El formato binario de `datos` está `[por definir]` hasta ver la salida del firmware.

## 7. `analisis.db` (1.1.0 en adelante)

Esquema provisional. Cada algoritmo tiene su tabla y ninguna depende de otra (RES-17).

```sql
CREATE TABLE intensidad_evento (           -- 1.1.0
    evento_id         TEXT    NOT NULL,    -- Referencia lógica a eventos.evento_movimiento
    version_algoritmo TEXT    NOT NULL,
    nivel             TEXT    NOT NULL CHECK (nivel IN ('leve', 'moderado', 'intenso')),
    calculado_en      INTEGER NOT NULL,
    PRIMARY KEY (evento_id, version_algoritmo)
);

CREATE TABLE caida (                       -- 1.3.0
    id                TEXT    PRIMARY KEY, -- UUID: alertas.db lo referencia
    sensor_id         TEXT    NOT NULL,    -- Referencia lógica a casa.sensor
    version_algoritmo TEXT    NOT NULL,
    instante          INTEGER NOT NULL
);

CREATE TABLE estimacion_personas (         -- 1.4.0
    id                INTEGER PRIMARY KEY,
    version_algoritmo TEXT    NOT NULL,
    instante          INTEGER NOT NULL,
    personas          INTEGER NOT NULL CHECK (personas >= 0)
);
CREATE INDEX ix_estimacion_instante ON estimacion_personas (instante);
```

## 8. `alertas.db` (1.3.0)

```sql
CREATE TABLE alerta (
    id         INTEGER PRIMARY KEY,
    tipo       TEXT    NOT NULL CHECK (tipo IN ('caida')),
    origen_id  TEXT    NOT NULL,           -- Referencia lógica a analisis.caida
    creada_en  INTEGER NOT NULL,
    estado     TEXT    NOT NULL CHECK (estado IN ('pendiente', 'enviada', 'fallida')),
    intentos   INTEGER NOT NULL DEFAULT 0 CHECK (intentos >= 0),
    enviada_en INTEGER,
    error      TEXT,
    UNIQUE (tipo, origen_id),              -- Un mismo suceso no genera dos alertas
    CHECK ((estado = 'enviada') = (enviada_en IS NOT NULL))
);
```

## 9. `acceso.db` (0.2.0)

```sql
CREATE TABLE usuario (
    id              INTEGER PRIMARY KEY,
    nombre          TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    papel           TEXT    NOT NULL CHECK (papel IN ('residente', 'administrador')),
    contrasena_hash TEXT    NOT NULL,      -- Incluye la sal y los parámetros del algoritmo
    activo          INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    creado_en       INTEGER NOT NULL
);

CREATE TABLE sesion (
    token_hash TEXT    PRIMARY KEY,        -- Nunca se guarda el token en claro
    usuario_id INTEGER NOT NULL REFERENCES usuario (id) ON DELETE CASCADE,
    creada_en  INTEGER NOT NULL
);
CREATE INDEX ix_sesion_usuario ON sesion (usuario_id);

CREATE TABLE intento_fallido (
    id       INTEGER PRIMARY KEY,
    nombre   TEXT    NOT NULL COLLATE NOCASE,  -- Nombre escrito, exista o no la cuenta
    origen   TEXT    NOT NULL,                 -- Dirección IP
    instante INTEGER NOT NULL
);
CREATE INDEX ix_intento ON intento_fallido (nombre, origen, instante);
```

- La caducidad (RNF-23) se calcula con `creada_en`.
- Desactivar una cuenta o cambiar su contraseña borra todas sus sesiones en la misma transacción.
- Las cuentas se crean desde la línea de órdenes (CU-14). No hay ninguna cuenta ni contraseña por defecto.

## 10. Conservación

| Datos | Conservación | Quién borra |
|---|---|---|
| `evento_movimiento` cerrados y `evento_sensor` | 365 días, configurable (RF-12) | `ingesta` |
| Sesiones | Hasta que se borran a mano (RF-16) | `captura` |
| Resultados de análisis | Igual que los eventos | `analisis` |
| Alertas | Igual que los eventos | `alertas` |
| Habitaciones, sensores y asignaciones | Indefinida | Nadie |
| Cuentas | Indefinida: se desactivan | Nadie |
| Sesiones | Hasta que caducan o se cierran | `panel` (`acceso`) |
| Intentos fallidos | 24 h | `panel` (`acceso`) |
