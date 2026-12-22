# Laboratorio Wi‑Fi CSI

Sistema para detectar el movimiento de personas en interiores **usando solo la señal Wi‑Fi**, sin cámaras, micrófonos ni sensores de movimiento.

Unos microcontroladores con Wi‑Fi miden cómo se propaga la señal del router (CSI, *Channel State Information*). Cuando alguien se mueve, la señal cambia. Esos cambios se envían a un servidor, que los guarda, los analiza y avisa cuando detecta actividad.

---

## Objetivo

Detectar si hay **movimiento** en varias habitaciones a partir de las variaciones de la señal Wi‑Fi, de forma no intrusiva y respetuosa con la privacidad. Una persona quieta puede no detectarse.

El proyecto es también un **laboratorio**: se guardan datos propios para experimentar con distintas configuraciones y para desarrollar algoritmos de detección cada vez más avanzados.

> **Estado:** en fase de especificación. Todavía no hay código; las funcionalidades siguientes son las previstas.

---

## Funcionalidades

### Detección
- Detección de movimiento por habitación.
- Estimación de la intensidad del movimiento.
- Detección de caídas con una sola persona en casa, con alerta al móvil.
- Estimación del número de personas.

### Laboratorio de datos
- Laboratorio en vivo: qué se lee, cómo lo analiza cada algoritmo y a qué conclusión llega.
- Sesiones etiquetadas: periodos en los que se guarda todo, con la situación y la configuración en que se grabó.
- Revisión y comparación de sesiones.
- Histórico de eventos de movimiento.
- Comparación de configuraciones: tipo de antena, posición del sensor y modo de captura.

### Acceso
- Panel web con inicio de sesión para consultar el estado, el histórico y un mapa 2D de la casa.
- Dos papeles: residente (consulta) y administrador (consulta y configuración).
- Acceso remoto desde el móvil o el ordenador mediante Tailscale, con HTTPS y sin exponer el panel a Internet. También hace falta Tailscale para abrirlo desde casa.

### Evolución prevista
Algoritmos propios, de menor a mayor dificultad:
1. Movimiento sí o no.
2. Intensidad del movimiento.
3. Detección de caídas.
4. Conteo de personas.

### Fuera de alcance
- Identificar a las personas: el sistema detecta movimiento, no quién lo produce.
- Cámaras, audio y asistente de voz.
- Contar personas por habitación o localizar a alguien dentro de ella.

---

## Cómo funciona

```
Router Wi‑Fi ──señal──▶ Sensores ESP32-C6 ──MQTT──▶ Servidor ──▶ Panel y alertas
                        (uno por habitación)        (almacena y analiza)
```

1. Cada sensor intercambia paquetes con el router (o con otro sensor) y mide el CSI.
2. El sensor detecta movimiento en local o envía los datos en bruto al servidor.
3. El servidor guarda los datos, los analiza y muestra el estado en el panel.

### Módulos del servidor

Cada módulo es un proceso independiente y, si guarda datos, tiene su propia base SQLite. Así, el fallo de uno afecta lo menos posible al resto.

| Módulo | Función |
|---|---|
| `ingesta` | Convierte los mensajes de los sensores en estados y eventos |
| `panel` | Muestra los datos, gestiona habitaciones y sensores, y controla el acceso |
| `captura` | Graba sesiones etiquetadas: lecturas, CSI en bruto y resultados |
| `analisis` | Ejecuta los algoritmos propios (movimiento, intensidad, caídas y número de personas) y publica sus pasos |
| `alertas` | Envía avisos al móvil |
| `simulador` | Imita a los sensores para probar el servidor sin placas |

El panel se divide a su vez en secciones independientes. El detalle está en [`restricciones.md`](especificacion/restricciones.md) (RES-12 a RES-17, RES-23 a RES-25 y RES-27 a RES-29).

---

## Stack

| Capa | Herramientas |
|---|---|
| **Sensores** | Seeed Studio XIAO ESP32-C6 (Wi‑Fi 6 a 2,4 GHz, antena integrada o externa) |
| **Firmware** | ESPHome + ESPectre para la detección; ESP-IDF con `esp-csi` para la captura en bruto |
| **Servidor** | Ubuntu Server; módulos propios en Python |
| **Comunicación** | MQTT sobre Wi‑Fi |
| **Almacenamiento** | SQLite, un archivo por módulo (el panel usa dos) |
| **Panel** | Servicio web propio, sin Home Assistant |
| **Acceso al panel** | Tailscale, con HTTPS |

---

## Documentación

La especificación detallada está en [`especificacion/`](especificacion/):

| Documento | Contenido |
|---|---|
| [`requisitos.md`](especificacion/requisitos.md) | Requisitos funcionales y no funcionales |
| [`restricciones.md`](especificacion/restricciones.md) | Restricciones del proyecto |
| [`casos_de_uso/catalogo_cu.md`](especificacion/casos_de_uso/catalogo_cu.md) | Catálogo de casos de uso, con enlace a cada especificación |
| [`matriz_trazabilidad.md`](especificacion/matriz_trazabilidad.md) | Trazabilidad entre requisitos y casos de uso |
| [`base_datos.md`](especificacion/base_datos.md) | Especificación de la base de datos |
| [`design.md`](especificacion/design.md) | Diseño técnico |
