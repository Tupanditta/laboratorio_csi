# Diseño técnico

Este documento fija los lenguajes, herramientas, métodos y protocolos con los que se implementa lo especificado en `especificacion/`. No contiene código. Si una decisión de este documento contradice una regla, un requisito o una restricción, prevalece la especificación y este documento debe corregirse.

**Alcance actual:** el servidor. La interfaz web y móvil está en [`interfaz.md`](interfaz.md).

**Estado de las decisiones:** todas las de este documento están confirmadas por el propietario. Lo que falta por decidir se marca como `[por definir]` y se resume en la sección 13.

---

## 1. Resumen de decisiones

| Tema | Decisión | Estado |
|---|---|---|
| Lenguaje | Python 3.12 o posterior | Decidido (RES-09) |
| Comunicación | MQTT | Decidido (RES-10) |
| Datos | SQLite, un archivo por módulo escritor y dos en el panel | Decidido (RES-11, RES-14) |
| Integración | Servicio propio, sin Home Assistant | Decidido (RES-08) |
| Arquitectura | Un proceso por módulo | Decidido (RES-12) |
| Acceso al panel | Tailscale con HTTPS, e inicio de sesión | Decidido (RES-26, RF-22) |
| Firmware | ESPHome + ESPectre; ESP-IDF + `esp-csi` | Decidido (RES-07) |
| Broker | Mosquitto | Decidido |
| Cliente MQTT | `paho-mqtt` | Decidido |
| Servidor web | FastAPI con Uvicorn | Decidido |
| Validación de mensajes | Pydantic | Decidido |
| Acceso a SQLite | Módulo `sqlite3` de Python, con SQL escrito a mano | Decidido |
| Cálculo | NumPy | Decidido |
| Contraseñas | Argon2id, con `argon2-cffi` | Decidido |
| Interfaz | HTML, CSS y JavaScript servidos por el panel (`interfaz.md`) | Decidido |
| Pruebas y estilo | `pytest` y `ruff` | Decidido |
| Ejecución | Servicios de `systemd` | Decidido |

**Motivos de las elecciones técnicas:**
- **Mosquitto:** consume poco, y ofrece usuarios, permisos por tema y mensajes retenidos.
- **FastAPI:** permite dividir las rutas por sección y enviar datos en vivo. Comparte Pydantic con los mensajes MQTT.
- **`sqlite3` sin ORM:** el esquema ya está escrito en SQL y es pequeño; una capa más no aporta claridad.
- **`systemd` en lugar de contenedores:** ya viene en Ubuntu Server, reinicia los procesos caídos y no añade carga al E6410.

> Comprobado en el E6410: la versión elegida de NumPy funciona en su procesador, que no admite AVX. El instalador lo vuelve a comprobar en cada actualización.

---

## 2. Visión general

```
 Placas #1 y #2 ──┐                      ┌── Placa #3 (CSI en bruto)
 (ESPectre)       │                      │
                  ▼                      ▼
        ┌──────────────── Broker MQTT ────────────────┐
        │   lab/sensores/…  (formato de las placas)   │
        │   lab/v1/…        (mensajes internos)       │
        └───┬─────────┬──────────┬──────────┬─────────┘
            ▼         ▼          ▼          ▼
         ingesta   captura    analisis   alertas ──▶ móvil
            │         │          │          │
            ▼         ▼          ▼          ▼
       eventos.db captura.db analisis.db alertas.db
            └─────────┴────┬─────┴──────────┘
                           ▼ solo lectura
                         panel ◀──▶ casa.db, acceso.db
                           │
                           ▼ Tailscale (HTTPS)
                        navegador
```

El panel también usa MQTT interno, para la salud, los datos en vivo y las órdenes de grabación. El `simulador` ocupa el lugar de las placas y publica en los mismos temas.

---

## 3. Estructura del código

```
code/
├── .venv/            Entorno virtual (ignorado por Git)
├── .env              Secretos de desarrollo (ignorado por Git)
├── env.ejemplo       Variables necesarias, con valores inventados
├── requirements.txt  Dependencias con versión fijada
├── contratos/        Definición de los mensajes. Sin lógica (RES-13)
├── ingesta/
├── simulador/
├── captura/
├── analisis/
│   ├── movimiento/   Un paquete por algoritmo (RES-17)
│   ├── intensidad/
│   ├── caidas/
│   └── personas/
├── alertas/
├── panel/
│   ├── nucleo/
│   ├── comun/
│   └── …             Un paquete por sección de RES-23
├── firmware/         Configuración de ESPHome y proyecto ESP-IDF
└── despliegue/       Broker, permisos y servicios de systemd
```

Las carpetas se crean cuando llega su versión, no antes.

### Dentro de cada módulo

| Pieza | Contiene | No puede |
|---|---|---|
| Entrada | Suscripción a MQTT o rutas web; valida lo que llega | Decidir |
| Lógica | Reglas y cálculos | Usar MQTT, SQLite ni leer el reloj: recibe todo como datos |
| Datos | Todo el SQL y las migraciones | Contener reglas |
| Salida | Publicación en MQTT o respuestas | Decidir |
| `pruebas/` | Pruebas del módulo | Depender de otro módulo |

Las secciones del panel siguen RES-25: rutas, lógica, datos y vistas. Las vistas se describen en `interfaz.md`.

**Código repetido:** la conexión a MQTT o a SQLite se repite en cada módulo a propósito. Son pocas líneas, y compartirlas haría que un error en ellas afectara a todos.

**Comprobación automática:** una prueba revisa los `import` y falla si un módulo importa otro, o una sección otra sección (RES-13, RES-24).

---

## 4. MQTT

### 4.1. Convenciones

- **Formato:** JSON en UTF-8, salvo el CSI, que es binario.
- **Instantes:** milisegundos en UTC, igual que en la base de datos.
- **Validación:** quien recibe valida contra `contratos`. Lo inválido se descarta y se anota (RNF-06).
- **Compatibilidad:** añadir un campo opcional es compatible, y los campos desconocidos se ignoran. Quitar o cambiar un campo exige `lab/v2/` (RES-16).
- **QoS 0:** datos continuos, donde perder uno no importa. **QoS 1:** eventos, órdenes y estados. Con QoS 1 puede llegar un mensaje repetido, así que se reconocen por su identificador.

### 4.2. Temas de las placas

| Tema | Publica | Interpreta |
|---|---|---|
| `lab/sensores/<sensor_id>/…` (ver `base_datos.md`, sección 3) | Placas #1 y #2, simulador | `ingesta` |
| `lab/sensores/<sensor_id>/csi/bruto` | Placa #3, simulador | `captura` |
| `lab/sensores/<sensor_id>/status` | Todas | `ingesta` |

La placa #3 usa el mismo tema `status` y los mismos valores que ESPHome. Así `ingesta` conoce su conexión sin tratar su CSI.

### 4.3. Mensajes internos

| Tema | Publica | Reciben | QoS | Retenido | Contenido |
|---|---|---|---|---|---|
| `lab/v1/sensor/<id>/estado` | `ingesta` | `panel`, `analisis`, `captura` | 1 | Sí | `conectado`, `calibrando`, `movimiento`, `instante` |
| `lab/v1/sensor/<id>/lectura` | `ingesta` | `panel`, `analisis`, `captura` | 0 | No | `secuencia`, `instante`, `puntuacion`, `umbral`, `movimiento` |
| `lab/v1/sensor/<id>/evento` | `ingesta` | `analisis` | 1 | No | `evento_id`, `tipo` (inicio o fin), `instante`, `puntuacion_media`, `puntuacion_max` |
| `lab/v1/sensor/<id>/csi` | `captura` | `analisis`, `panel` | 0 | No | Lote binario (4.4) |
| `lab/v1/algoritmo/<nombre>/config/<id>` | `analisis`; `ingesta` para ESPectre | `panel`, `captura` | 1 | Sí | `version`, `parametros`, lista de pasos con su nombre y explicación |
| `lab/v1/algoritmo/<nombre>/traza/<id>` | `analisis` | `panel`, `captura` | 0 | No | `version`, `instante`, `pasos`, `conclusion`, `desde` |
| `lab/v1/caida` | `analisis` | `alertas` | 1 | No | `caida_id`, `sensor_id`, `habitacion`, `instante` |
| `lab/v1/captura/orden` | `panel` | `captura` | 1 | No | `orden_id`, `accion` (`iniciar`, `detener`, `corregir`, `eliminar`, `crear_carpeta`, `renombrar_carpeta`, `eliminar_carpeta`, `organizar`), datos |
| `lab/v1/captura/respuesta` | `captura` | `panel` | 1 | No | `orden_id`, `correcta`, `error`, `sesion_id` o `carpeta_id` |
| `lab/v1/captura/estado` | `captura` | `panel` | 1 | Sí | `sesion_id` en curso o nulo, `inicio`, recibidos, perdidos |
| `lab/v1/salud/<modulo>` | Cada módulo | `panel` | 1 | Sí | `estado`, `version`, `instante` |

- **Salud:** cada módulo publica `funciona` al conectar y cada 10 s. Su testamento MQTT (*last will*) publica `caido`. Si el mensaje tiene más de 30 s, el panel también lo muestra como «Caído»: así se detecta un proceso bloqueado.
- **Órdenes de grabación:** el panel espera 5 s la respuesta; si no llega, indica que `captura` no está disponible. Repetir un `orden_id` no repite la acción.
- **Organizar en carpetas:** la orden indica solo en qué carpetas se meten las sesiones y de cuáles se sacan, no la lista completa. Así dos ventanas abiertas a la vez no deshacen los cambios de la otra. Se aplica entera o no se aplica.
- **Configuración para una sesión:** la orden de iniciar incluye la antena, el modo, la distancia y la habitación de cada sensor. Así `captura` no necesita leer `casa.db`.
- **Caídas:** `alertas` usa una sesión MQTT persistente, para recibir al arrancar las que ocurrieron mientras estaba parado. El origen de `habitacion` en este mensaje queda `[por definir]` en la 1.3.0, porque `analisis` no lee `casa.db`.

### 4.4. Lote de CSI

Formato provisional para el simulador, versión `formato = 0`. El definitivo queda `[por definir]` hasta ver la salida real de la placa.

- **Cabecera del lote:** formato, secuencia, número de paquetes y número de subportadoras.
- **Cada paquete:** instante relativo de la placa, potencia (RSSI) y, por subportadora, parte imaginaria y real en un byte con signo cada una.
- **Tamaño:** 250 ms por lote como máximo, o el laboratorio no cumpliría RNF-26. `captura` los guarda tal como llegan, sin agruparlos: así la secuencia de cada uno permite contar los perdidos.

### 4.5. Seguridad del broker

- Sin conexiones anónimas. Un usuario y una contraseña por placa y por módulo (RNF-15).
- Permisos mínimos por usuario:

| Usuario | Puede publicar en | Puede leer |
|---|---|---|
| Cada placa | `lab/sensores/<su id>/#` | Sus propias órdenes (`…/command`) |
| `simulador` | `lab/sensores/sim-…` | Nada |
| `ingesta` | `lab/v1/sensor/+/estado`, `lectura` y `evento`; `lab/v1/algoritmo/espectre/#` | `lab/sensores/#` |
| `captura` | `lab/v1/sensor/+/csi`, `lab/v1/captura/respuesta` y `estado` | `lab/sensores/+/csi/bruto`, `lab/v1/#` |
| `analisis` | `lab/v1/algoritmo/#`, `lab/v1/caida` | `lab/v1/sensor/#` |
| `alertas` | — | `lab/v1/caida` |
| `panel` | `lab/v1/captura/orden` | `lab/v1/#` |

  Además, cada módulo publica en su propio `lab/v1/salud/<modulo>`. Los permisos del simulador se dan a identificadores concretos (`sim-1`, `sim-2`…), porque los comodines de MQTT no admiten prefijos parciales.
- El broker escucha solo en dos direcciones: la del propio servidor y, cuando hay placas, la de la red local (RES-21). No basta con el cortafuegos, porque Tailscale añade sus propias reglas y puede dejar pasar lo que `ufw` bloquea.
- En las versiones de Ubuntu con un perfil de AppArmor para Mosquitto, el instalador le permite leer sus contraseñas y permisos.
- **Riesgo aceptado:** las placas se conectan sin TLS, protegidas solo por el cifrado de la Wi‑Fi. Quien ya esté dentro de la red local podría intentar leer ese tráfico. ESPHome admite TLS si más adelante se quiere añadir.

---

## 5. `ingesta`

1. **Recibir:** el cliente MQTT valida el mensaje, le pone la hora y lo deja en una cola en memoria.
2. **Decidir:** la lógica aplica el mensaje al estado del sensor y devuelve los cambios.
3. **Guardar:** un único hilo escribe en `eventos.db`.
4. **Publicar:** se envían los mensajes internos, aunque la base esté bloqueada.

### Estados de un sensor

| Estado | Entra cuando | Efecto |
|---|---|---|
| Sin conexión | `offline`, pérdida del broker o falta de lecturas | Cierra el evento con `sin_conexion` |
| Calibrando | `calibrating = ON` | Cierra el evento con `calibracion` |
| Sin movimiento | `motion = OFF` | Cierra el evento con `normal` |
| Con movimiento | `motion = ON` | Abre un evento si no hay otro |

- **Falta de lecturas:** si un sensor conectado pasa 10 s sin enviar puntuación, su movimiento pasa a desconocido y se registra como una desconexión. Cubre el caso de una placa conectada pero sin CSI utilizable.
- **Tiempo parada:** al arrancar, si lo último guardado tiene 10 s o más, se registra una desconexión en ese instante. Sin ella, el histórico lo mostraría como un rato tranquilo.
- **Mensajes retenidos:** se aplica la tabla de `base_datos.md`, sección 5.
- **Base bloqueada:** la cola conserva todos los eventos durante al menos 60 s (RNF-07). Si crece demasiado, primero se descartan actualizaciones de puntuación, nunca inicios ni cierres.
- **Reinicio:** al arrancar se leen los eventos en curso de la base, para continuarlos o cerrarlos.
- **Limpieza:** una vez al día se borran los eventos caducados (RF-12), en lotes pequeños para no bloquear.

---

## 6. `simulador`

- Programa de línea de órdenes, con los escenarios de CU-06.
- Usa una semilla fija: el mismo escenario produce siempre los mismos mensajes. Es lo que permite comprobar RNF-27.
- Puede cortar la conexión sin despedirse, para provocar el testamento MQTT como en un apagón.
- El CSI sintético combina una señal estable, ruido y variaciones cuando hay movimiento.
- Ningún otro módulo sabe si los datos son simulados. Solo se distinguen por el prefijo `sim-`.

---

## 7. `captura`

- Convierte el CSI en bruto a mensajes internos siempre que haya datos, se grabe o no.
- Durante una sesión escribe en transacciones de aproximadamente un segundo, para no forzar el disco.
- Comprueba el espacio libre antes de empezar y cada minuto.
- Si al arrancar encuentra una sesión `en_curso`, la marca como `interrumpida`.
- La `secuencia` permite contar los datos perdidos (RNF-18).

---

## 8. `analisis`

- Cada algoritmo es un componente con la misma forma: recibe datos y devuelve pasos y conclusión. Se activa o desactiva por configuración.
- Un error en un algoritmo se anota y lo detiene solo a él. El proceso es común, así que un bloqueo total sí afecta a todos; lo detecta el mensaje de salud.
- La traza se publica como máximo 4 veces por segundo.

### Algoritmo propio de movimiento (0.3.0)

| Paso | Qué hace |
|---|---|
| 1. Amplitud | Calcula la intensidad de cada subportadora a partir de sus partes real e imaginaria |
| 2. Normalización | Compensa los cambios de ganancia del receptor, que no son movimiento |
| 3. Filtro | Quita valores aislados anómalos (filtro de Hampel) |
| 4. Variación | Mide cuánto cambia cada subportadora en una ventana de 1 s |
| 5. Resumen | Reduce todas las subportadoras a un solo valor con la mediana |
| 6. Decisión | Compara con el umbral y exige varias confirmaciones seguidas para cambiar de estado |

- El umbral inicial se obtiene de una sesión etiquetada como «habitación vacía».
- Se puede ejecutar sobre una sesión grabada con el mismo código que en vivo, para probar cambios con datos idénticos.

Los algoritmos de intensidad, caídas y conteo quedan `[por definir]` hasta tener sesiones reales.

---

## 9. `alertas` (1.3.0)

- Guarda la alerta antes de enviarla. La clave única de `alertas.db` evita duplicados.
- El envío está detrás de una pieza sustituible, para cambiar de servicio sin tocar el resto.
- Servicio de notificaciones, número de reintentos y antigüedad máxima: `[por definir]`.

---

## 10. `panel` (parte de servidor)

### 10.1. Estructura

- `nucleo` carga las secciones de una lista. Si una falla al cargar, se anota y las demás arrancan.
- Cada sección publica sus rutas bajo `/api/<seccion>/`.
- Un error no controlado devuelve un código 503 con el nombre de la sección, sin detalles internos.
- Las consultas a bases ajenas se abren en modo solo lectura y con un tiempo máximo de espera.
- Antes de leer una base ajena se comprueba su `user_version`. Si no es compatible, la sección responde «No disponible».
- **Límite conocido:** las secciones comparten proceso. Los errores quedan aislados, pero un bloqueo completo del proceso afecta a todo el panel.

### 10.2. Datos en vivo

- El servidor envía los cambios con *Server-Sent Events*: solo hace falta un sentido, y el navegador reconecta solo.
- `estado` consulta `eventos.db` una vez por segundo, suficiente para RNF-01.
- Lo guardado caduca: si `ingesta` lleva 15 s sin actualizar un sensor (5 min si estaba calibrando), se muestra «Sin datos».
- `laboratorio` recibe los datos por MQTT y los envía agrupados, al menos 4 veces por segundo (RNF-26).
- Si un navegador va lento, se descartan sus datos antiguos. Nunca se frena a los demás.

### 10.3. Acceso

- **HTTPS:** Tailscale Serve recibe las peticiones HTTPS, gestiona el certificado y las pasa al panel. El panel escucha solo en `127.0.0.1`, así que no se puede abrir desde la red local. No se usa Tailscale Funnel, que lo haría público.
- **Todo cerrado por defecto:** `nucleo` exige sesión en todas las rutas, salvo el inicio de sesión. Una ruta nueva queda protegida sin hacer nada.
- **Papel:** cada sección declara quién puede usarla. `configuracion`, `salud`, `laboratorio` y `sesiones` son solo para el administrador.
- **Sesión:** identificador aleatorio de 256 bits en una cookie `Secure`, `HttpOnly` y `SameSite=Strict`. En la base solo se guarda su hash. Caduca a los 30 días.
- **Flujos en vivo:** se cierran como máximo 60 s después de que la sesión deje de ser válida.
- **Peticiones que cambian datos:** se comprueba además que vienen del propio panel (cabecera `Origin`).
- **Contraseñas:** Argon2id, con las condiciones de RNF-25. Si la cuenta no existe se hace el mismo cálculo, para que el tiempo de respuesta no la delate.
- **Cuentas:** se gestionan con una orden de la sección `acceso` (CU-14).
- **Identidad de Tailscale:** no se usa para entrar; el inicio de sesión propio es siempre obligatorio.

> Comprobado al desplegar: Tailscale Serve indica la dirección de origen de cada petición (RNF-22 la necesita) y su configuración se conserva al reiniciar el servidor.

---

## 11. Operación

### Configuración
- Variables de entorno: `code/.env` en desarrollo y un archivo protegido fuera del repositorio en el servidor (RES-19).
- Cada módulo lee solo sus variables y se niega a arrancar si falta alguna, indicando cuál.
- Las bases se guardan en una carpeta configurable, fuera del repositorio en el servidor.

### Servicios
- Un servicio de `systemd` por módulo, con un usuario del sistema sin privilegios. Cada uno recibe solo su contraseña del broker y solo se comunica dentro del servidor.
- Se instala y se actualiza con una orden, que conserva la versión anterior (`code/despliegue/README.md`).
- Reinicio automático a los 5 s, sin límite de intentos (RNF-03).
- Ningún módulo depende de que otro haya arrancado: si falta el broker, reintenta.
- `analisis` tiene límites de memoria y procesador, para que no deje sin recursos a `ingesta`.

### Bases de datos
- Cada módulo crea y migra solo sus archivos al arrancar, con migraciones numeradas y en una transacción.
- Antes de migrar se hace una copia. Si la migración falla, el módulo no arranca y los demás siguen.
- **Copias:** diarias, conservando 7, de todas las bases salvo `captura.db`, por su tamaño. Están en el mismo disco, así que no protegen si este se rompe.

### Registros
- Cada módulo escribe en la salida estándar y `systemd` los guarda.
- Nunca se registran contraseñas, identificadores de sesión ni credenciales.

### Pruebas

| Tipo | Qué comprueba | Necesita |
|---|---|---|
| Lógica | Reglas y cálculos | Nada |
| Datos | Esquema, migraciones y consultas | SQLite temporal |
| Contratos | Que cada mensaje cumple su definición | Nada |
| Integración | Criterios de aceptación de los casos de uso | Broker local y simulador |
| Aislamiento | RNF-02 y RNF-27: parar módulos y comparar eventos | Broker local y simulador |

Las pruebas rápidas (las tres primeras) se ejecutan antes de cada PR; las otras, antes de cerrar una versión.

---

## 12. Orden de construcción

Primero todo el backend, comprobado con el simulador y sin interfaz:

1. Entorno, `contratos` y broker local.
2. `simulador`.
3. `ingesta` con `eventos.db`.
4. `panel`: `nucleo`, `acceso` y `configuracion`, solo la API.
5. `captura` y `analisis` con el algoritmo de movimiento.
6. `panel`: `laboratorio`, `sesiones`, `estado`, `historico` y `salud`, solo la API.

**Después, la interfaz,** en el orden de `interfaz.md`, sección 5.3. Los criterios de aceptación que hablan de lo que se *muestra* se comprueban en esa fase; mientras tanto se comprueba lo que devuelve la API.

---

## 13. Pendiente

| Tema | Se decide |
|---|---|
| Nombres reales de los temas de ESPectre y valor al calibrar | Con la primera placa (0.1.0) |
| Formato definitivo del CSI | Con la placa #3 (0.3.0) |
| Algoritmos de intensidad, caídas y conteo | Con sesiones reales |
| Servicio de notificaciones y habitación en las alertas | 1.3.0 |
| Tiempo máximo de una calibración antes de mostrar «Sin datos» | Con la primera placa (0.1.0) |
