# Interfaz web y móvil

Qué pantallas tiene el panel, qué muestra cada una y cómo se construyen. Qué hace el sistema está en los casos de uso; aquí no se repite, solo se indica cuál corresponde. Si algo de este documento contradice un requisito, una restricción o un caso de uso, prevalecen ellos.

**Alcance:** las secciones de la versión 1.0.0 y anteriores. El mapa (CU-10), las alertas (CU-11) y el número de personas (CU-12) se especificarán con su versión.

**Punto de partida:** los prototipos de `stitch/`. Fijan el aspecto; los textos, valores y nombres que contienen son de ejemplo. Lo que cambia respecto a ellos está en la sección 6.

---

## 1. Decisiones

| Tema | Decisión | Motivo |
|---|---|---|
| Nombre visible | Ondas | Es el de los prototipos |
| Tecnología | HTML, CSS y JavaScript del propio navegador, sin framework ni paso de compilación | El servidor solo necesita Python: no hay que instalar ni mantener Node.js |
| Páginas | Una por sección, servida por el panel | Un error en una página no puede afectar a otra (RNF-04) |
| Gráficas | uPlot, copiada en el repositorio con su licencia | Pequeña, dibuja bien datos en vivo y admite huecos |
| Letras e iconos | Los de los prototipos, copiados en el repositorio | El panel no pide nada a otros servidores (RES-31) |
| Móvil | La misma web, adaptada. Sin aplicación aparte | Una sola interfaz que mantener. Se puede añadir a la pantalla de inicio |
| Tema | Claro y oscuro. Por defecto, el del dispositivo | Se puede cambiar, y se recuerda en ese navegador |
| Navegadores | Versiones actuales de Chrome, Edge, Firefox y Safari | |
| Pruebas | Playwright para Python, solo en desarrollo | Comprueba las páginas en un navegador real, en móvil y ordenador |

---

## 2. Estructura común

### 2.1. Direcciones

| Página | Dirección | Papel | Caso de uso |
|---|---|---|---|
| Inicio de sesión | `/entrar` | Sin sesión | CU-13 |
| Estado | `/estado` | Residente | CU-03 |
| Histórico | `/historico` | Residente | CU-04 |
| Laboratorio | `/laboratorio` | Administrador | CU-15 |
| Sesiones | `/sesiones` | Administrador | CU-08, CU-09 |
| Configuración | `/configuracion` | Administrador | CU-05 |
| Salud | `/salud` | Administrador | CU-07 |

- `/` lleva a `/estado`.
- Lo elegido en la página (sesión, periodo, habitación, sensor) queda en la dirección, para poder volver atrás, recargar o guardarla en favoritos.

### 2.2. Navegación

| Ancho | Navegación |
|---|---|
| Ordenador (desde 840 px) | Barra superior con el nombre, las secciones permitidas, el cambio de tema y el menú de la cuenta |
| Móvil (menos de 840 px) | Arriba, el nombre, el tema y la cuenta. Abajo, una barra fija con las secciones |

- **Barra inferior del residente:** Estado e Histórico.
- **Barra inferior del administrador:** Estado, Histórico, Laboratorio, Sesiones y Más. «Más» abre Configuración y Salud.
- El residente no ve las secciones de administrador. Si escribe su dirección, se le indica que no tiene permiso y se le ofrece ir al inicio.
- **Menú de la cuenta:** nombre, papel y «Cerrar sesión». El botón muestra la inicial del nombre de la cuenta.
- Mientras se graba una sesión, `laboratorio` y `sesiones` muestran un aviso con su nombre, su duración y el botón de detener.

### 2.3. Aspecto

Los colores, letras, espacios, esquinas y duraciones son los de `stitch/…/ondas_sistema_de_dise_o.md`. Además:

- **Contraste:** los pares de texto y fondo de la paleta cumplen el 4,5:1 de RNF-16 en ambos temas. El color `outline-variant` no llega a 3:1, así que solo sirve para adornos: los bordes de campos y botones usan `outline`.
- **Un solo color destacado por estado:**

| Estado | Color | Icono |
|---|---|---|
| Movimiento | `primary-container` | Ondas |
| Sin movimiento | `surface-container-high` | Línea horizontal |
| Calibrando | `secondary-container` | Ajustes |
| Sin datos | `surface-variant`, con borde discontinuo | Señal tachada |

- **Funciona, Caído y Desconocido** (salud) usan `primary-container`, `error-container` y `surface-variant`, cada uno con su icono y su texto.
- **Movimiento reducido:** si el dispositivo lo pide, no hay transiciones.

### 2.4. Textos y tiempos

- Español, frases cortas, mayúscula solo al principio. Sin lenguaje de alarma ni la palabra «vacía» para hablar del estado de una habitación (RES-01).
- Fechas y horas en la zona horaria del dispositivo, en formato de 24 h.
- La duración se calcula con la hora del servidor, que acompaña a los datos, para que un reloj mal puesto en el móvil no la falsee.

| Duración | Se escribe |
|---|---|
| Menos de 1 min | `18 s` |
| Menos de 1 h | `12 min` |
| Menos de 24 h | `1 h 20 min` |
| Más | `3 días` |

### 2.5. Situaciones comunes a todas las páginas

| Situación | Qué se ve |
|---|---|
| Cargando | El hueco del contenido, sin mover el resto al llegar |
| No hay nada que mostrar | Una frase que lo explica y, si procede, el siguiente paso |
| La sección falla (503) | «No disponible» y «Reintentar» en su contenido. El menú sigue funcionando |
| Se corta la conexión en directo | «Sin conexión con el panel», con lo último recibido atenuado. Reconecta solo |
| La sesión ha caducado | Inicio de sesión. Al entrar se vuelve a la misma página |
| Un dato no es válido | El mensaje junto al campo, sin borrar lo escrito |
| Una acción tarda | El botón queda desactivado e indica qué se está haciendo |

En las páginas en directo, si pasan 10 s sin recibir nada, se trata como un corte aunque la conexión parezca abierta.

### 2.6. Accesibilidad

- Todo se puede usar con el teclado, con el foco siempre visible.
- Los botones y enlaces miden al menos 44 × 44 px en el móvil.
- Los cambios de estado se anuncian a los lectores de pantalla solo cuando cambian, no con cada dato.
- Cada gráfica tiene al lado su valor actual en texto.

---

## 3. Pantallas del residente

### 3.1. Inicio de sesión (CU-13)

- **Contenido:** nombre «Ondas», campo de usuario, campo de contraseña con opción de mostrarla y botón «Entrar».
- Los campos llevan las marcas que usan los gestores de contraseñas.
- **Mensajes:** «Usuario o contraseña incorrectos», «Demasiados intentos. Prueba más tarde» y «Acceso no disponible». Tras un error se conserva el usuario y se vacía la contraseña.
- Tras entrar se abre la página que se había pedido. Solo se aceptan direcciones del propio panel.
- No hay registro ni recuperación de contraseña: las cuentas se gestionan en el servidor (CU-14).

### 3.2. Estado (CU-03)

- **Contenido:** una tarjeta por habitación con sensor: nombre, estado con icono y texto, y «desde hace…».
- **Disposición:** 2 columnas en móvil; en ordenador, las que quepan de al menos 220 px. En orden alfabético, para que las tarjetas no cambien de sitio al cambiar de estado.
- Si el inicio es estimado, «desde hace al menos…». Si no se sabe, no se muestra tiempo.
- **Sin habitaciones:** «Todavía no hay habitaciones con sensor». Al administrador se le ofrece ir a Configuración.
- Se actualiza en directo.

### 3.3. Histórico (CU-04)

- **Filtros:** habitación («Todas», cada una y «Sin asignar»; las desactivadas, al final y señaladas) y periodo (últimas 24 h, hoy, ayer, 7 días, 30 días u otro con inicio y fin).
- **Lista:** agrupada por días, del más reciente al más antiguo. Cada movimiento muestra habitación, inicio, fin o «En curso», y duración.
- **Huecos:** los intervalos sin datos y calibrando aparecen intercalados en su sitio, con aspecto distinto al de un movimiento.
- Se cargan 500 movimientos y se ofrece «Ver más». Solo se enseñan los huecos del tramo ya cargado, para no dar a entender que antes no hubo movimientos.
- **Señales:**

| Dato | Texto |
|---|---|
| Inicio estimado | «Empezó antes de esta hora» |
| Cierre `sin_conexion` | «Cortado: el sensor dejó de dar datos» |
| Cierre `calibracion` | «Cortado por una calibración» |
| Cierre `recuperacion` | «Fin aproximado» |
| Sin fin y sin confirmar que siga | «Se perdió la señal: no se sabe cuándo terminó» |

- **Sin movimientos:** «No hay movimientos en este periodo». Si hubo huecos, se añade «pero hubo ratos sin datos» y se muestran.

---

## 4. Pantallas del administrador

### 4.1. Laboratorio (CU-15)

- **Controles:** sensor, algoritmo, «Pausar» y «Grabar sesión». El algoritmo ofrece solo los que publica ese sensor.
- **Avisos junto al título:** «Sensor simulado» si empieza por `sim-`, y «Experimental» con el algoritmo propio.
- **Cuatro etapas en orden**, cada una con la frase que explica qué hace. Las gráficas muestran los últimos 30 s.

| Etapa | Algoritmo propio | ESPectre |
|---|---|---|
| 1. Lectura | Potencia (RSSI) en el tiempo, y partes real e imaginaria de cada subportadora en el último paquete | Puntuación que envía la placa |
| 2. Análisis | Una ficha por paso con su nombre, su explicación, su valor y su gráfica. Los pasos con un valor por subportadora se dibujan por subportadora | «Este análisis se hace dentro de la placa y no se puede ver» |
| 3. Decisión | Valor final y umbral en la misma gráfica, y los demás parámetros en texto | Puntuación y umbral en la misma gráfica |
| 4. Conclusión | Resultado y desde cuándo | Resultado y desde cuándo |

- Los pasos, sus nombres, sus explicaciones y sus valores son los que publica el algoritmo. La página no calcula ninguno (RES-27), así que un algoritmo nuevo aparece sin cambiarla.
- **Pausar** congela lo que se ve. Al reanudar se sigue con los datos actuales, y el tramo no visto queda como hueco.
- **Etapa parada:** si lleva más de 3 s sin datos, lo indica con «Sin datos nuevos desde hace…». Las demás siguen.
- **Grabar sesión** abre el formulario de 4.2 con ese sensor ya elegido.
- En el móvil, las etapas y sus fichas van en una columna.

### 4.2. Sesiones (CU-08 y CU-09)

**Lista:** nombre, fecha, duración, estado (en curso, completa o interrumpida), etiquetas y carpetas. Se filtra por carpeta y por etiquetas, a la vez si se quiere. Se pueden elegir varias sesiones para guardarlas en carpetas; con dos exactas, también compararlas. En el móvil, cada sesión es una tarjeta.

**Carpetas:** a la izquierda de la lista; en el móvil, en una fila encima.

- «Todas», cada carpeta y «Sin carpeta», con su número de sesiones. La elegida queda en la dirección de la página.
- Una sesión puede estar en varias. No hay carpetas dentro de carpetas ni nombres repetidos.
- El botón «Carpetas», en la lista y en el detalle, muestra las carpetas con casillas y permite crear una. Si solo algunas de las sesiones elegidas están en una carpeta, su casilla aparece a medias y no cambia mientras no se toque.
- Dentro de una carpeta se le puede cambiar el nombre o eliminarla. La confirmación aclara que las sesiones se conservan.

**Nueva sesión:**

| Campo | Detalle |
|---|---|
| Nombre | Obligatorio, hasta 80 caracteres |
| Situación | Al menos una etiqueta. Al escribir se proponen las que ya existen |
| Configuración | Etiquetas opcionales |
| Sensores | Los registrados y activos, con su habitación y su antena. Al menos uno, conectado |
| Modo y distancia al router | Por sensor. La distancia es opcional |
| Carpetas | Opcionales. Si se entra desde una carpeta, viene marcada. No aparece si no hay ninguna |
| Notas | Opcionales |

- Se recuerda que los textos describen la situación, nunca a la persona (RES-30).
- Si no se elige un sensor de laboratorio, se avisa de que la sesión no tendrá la señal en bruto.
- Mientras se graba se ven la duración y los datos recibidos y perdidos. Si `analisis` no funciona, se avisa de que faltan sus resultados.

**Detalle:** las carpetas, la configuración y los datos recibidos y perdidos. Debajo, las mismas cuatro etapas del laboratorio sobre una línea de tiempo con cursor: al moverlo se ven los valores de ese instante. Los datos perdidos se ven como huecos, sin unirlos con una línea. Permite corregir los datos descriptivos y eliminar la sesión, con confirmación.

**Comparación:** dos sesiones alineadas desde su inicio, una debajo de otra y con la misma escala. Encima, las diferencias de etiquetas, sensores y algoritmos. Si las versiones son distintas, se avisa de que las puntuaciones pueden no ser comparables.

Si `captura` no funciona, se puede consultar todo, y las acciones aparecen desactivadas con el motivo.

### 4.3. Configuración (CU-05)

- **Sin registrar:** primero, y solo si hay. Cada sensor que envía datos sin estar registrado, con «Registrar». Si no se pueden leer, se indica y el resto sigue funcionando.
- **Habitaciones:** nombre, sensores que tiene y acciones de cambiar el nombre y desactivar.
- **Sensores:** nombre, identificador, uso, antena, habitación y acciones de editar, asignar y desactivar.
- Las desactivadas van aparte, plegadas, con «Activar». No se ofrece borrar.
- **Confirmaciones:** al trasladar un sensor que ya está en otra habitación y al desactivar algo que está en uso, indicando qué cambiará.

### 4.4. Salud (CU-07)

- **Resumen arriba:** «Todo funciona» o qué falla.
- **Broker, módulos y sensores:** estado, última señal y, en los módulos, versión. Si uno está caído, qué funciones quedan afectadas.
- El simulador solo aparece mientras está en marcha.
- Se actualiza cada 5 s.

---

## 5. Construcción

### 5.1. Archivos

```
panel/
├── nucleo/vistas/       Plantilla de la página, menú y arranque
├── comun/vistas/        Estilos, letras, iconos, gráficas, fechas y avisos
└── <seccion>/vistas/    Lo propio de cada sección
```

- El código de una sección solo puede usar el suyo y el de `comun` (RES-24). Lo comprueba una prueba, como en Python.
- El menú se construye con las secciones cargadas y permitidas: quitar una no exige tocar las demás.
- Todo lo que llega del servidor se escribe como texto, nunca como HTML.

### 5.2. Qué falta en el servidor

| Cambio | Para qué |
|---|---|
| Servir `/entrar`, las páginas y sus recursos | Hoy el panel solo ofrece la API |
| Redirigir a `/entrar` al abrir una página sin sesión | La API sigue respondiendo 401 |
| Consultar qué secciones hay para el usuario | Construir el menú |
| Cabecera `Content-Security-Policy` que solo admita recursos propios | Impedir que se ejecute código ajeno (RES-31) |

- Sin sesión solo se sirven la página de entrada y los recursos que necesita (RNF-20). Las páginas y el código de cada sección exigen su papel, igual que su API.
- Las rutas de datos ya existen. Se añaden la de la grabación en curso (`/api/sesiones/grabacion`) y las de las carpetas (`/api/sesiones/carpetas`).

### 5.3. Orden

Una rama por fila. Con la última, el prototipo está completo.

| # | Rama | Contenido |
|---|---|---|
| 1 | `feat/interfaz-base` | Páginas, menú, tema, componentes comunes e inicio de sesión |
| 2 | `feat/interfaz-estado` | Estado |
| 3 | `feat/interfaz-historico` | Histórico |
| 4 | `feat/interfaz-configuracion` | Configuración |
| 5 | `feat/interfaz-salud` | Salud |
| 6 | `feat/interfaz-laboratorio` | Laboratorio y gráficas |
| 7 | `feat/interfaz-sesiones` | Sesiones |

---

## 6. Diferencias con los prototipos

| Prototipo | Se hace | Motivo |
|---|---|---|
| Letras, iconos y estilos cargados de Internet | Copiados en el panel | RES-31 |
| Etapa 1 con la amplitud de las subportadoras | RSSI y partes real e imaginaria; la amplitud pasa a la etapa 2 | La amplitud es el primer paso del algoritmo, y la página no calcula (RES-27) |
| ESPectre con la señal de las subportadoras | Solo su puntuación | Esas placas no envían la señal en bruto (RES-28) |
| Cinco pasos fijos | Los que publique el algoritmo | RES-27 |
| Avisos «Experimental» y «Sensor simulado» en la barra | Junto al título del laboratorio | Dependen del sensor y del algoritmo elegidos |
| Nombre, apellido y «Hogar principal» | Nombre de la cuenta y papel | Son los únicos datos que tiene una cuenta |
| Luna para «Sin movimiento» | Línea horizontal | La luna ya es el botón de tema, y sugiere que alguien duerme (RES-01) |
| Sin las demás secciones | Se añaden con el mismo estilo | No se prototiparon |

---

## 7. Pendiente

| Tema | Se decide |
|---|---|
| Fluidez del laboratorio en el E6410 con varios navegadores | Al desplegar |
| Mapa, alertas y número de personas | Con su versión |
