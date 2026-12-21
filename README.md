# Laboratorio Wi‑Fi CSI

Sistema para detectar presencia y movimiento de personas en interiores **usando solo la señal Wi‑Fi**, sin cámaras, micrófonos ni sensores de movimiento.

Unos microcontroladores con Wi‑Fi miden cómo se propaga la señal del router (CSI, *Channel State Information*). Cuando alguien se mueve, la señal cambia. Esos cambios se envían a un servidor, que los guarda, los analiza y avisa cuando detecta actividad.

---

## Objetivo

Detectar si hay **movimiento o presencia** en varias habitaciones a partir de las variaciones de la señal Wi‑Fi, de forma no intrusiva y respetuosa con la privacidad.

El proyecto es también un **laboratorio**: se guardan datos propios para experimentar con distintas configuraciones y para desarrollar algoritmos de detección cada vez más avanzados.

---

## Funcionalidades

### Detección
- Detección de movimiento o presencia por habitación.
- Estimación de la intensidad del movimiento.
- Eventos y alertas cuando se detecta actividad.

### Laboratorio de datos
- Captura y almacenamiento de datos CSI en bruto.
- Histórico de eventos de movimiento.
- Visualización y análisis de los datos capturados.
- Comparación de configuraciones: tipo de antena, posición del sensor y modo de captura.

### Acceso
- Panel web para consultar el estado y el histórico.
- Acceso remoto seguro desde el móvil o el ordenador.

### Evolución prevista
Algoritmos propios, de menor a mayor dificultad:
1. Movimiento sí o no.
2. Intensidad del movimiento.
3. Conteo de personas.
4. Reconocimiento de actividades (andar, estar sentado, caída).
5. Localización aproximada dentro de una habitación.

### Fuera de alcance
- Identificar a las personas: el sistema detecta movimiento, no quién lo produce.
- Cámaras, audio y asistente de voz.

---

## Cómo funciona

```
Router Wi‑Fi ──señal──▶ Sensores ESP32-C6 ──datos──▶ Servidor ──▶ Panel y alertas
                        (uno por habitación)         (almacena y analiza)
```

1. Cada sensor intercambia paquetes con el router (o con otro sensor) y mide el CSI.
2. El sensor detecta movimiento en local o envía los datos en bruto al servidor.
3. El servidor guarda los datos, los analiza y publica el estado en el panel.

---

## Stack

| Capa | Herramientas |
|---|---|
| **Sensores** | Seeed Studio XIAO ESP32-C6 (Wi‑Fi 6 a 2,4 GHz, antena integrada o externa) |
| **Firmware** | ESPHome + ESPectre para la detección; ESP-IDF con `esp-csi` para la captura en bruto |
| **Servidor** | Ubuntu Server |
| **Análisis** | Python |
| **Comunicación** | Wi‑Fi; protocolo por decidir (UDP o MQTT) |
| **Almacenamiento** | Base de datos por decidir (SQLite, PostgreSQL o de series temporales) |
| **Integración y panel** | Por decidir: Home Assistant o servicio propio |
| **Acceso remoto** | Tailscale |

---

## Documentación

La especificación detallada está en [`especificacion/`](especificacion/):

| Documento | Contenido |
|---|---|
| [`requisitos.md`](especificacion/requisitos.md) | Requisitos funcionales y no funcionales |
| [`restricciones.md`](especificacion/restricciones.md) | Restricciones del proyecto |
| [`casos_de_uso/catalogo_cu.md`](especificacion/casos_de_uso/catalogo_cu.md) | Catálogo de casos de uso |
| [`matriz_trazabilidad.md`](especificacion/matriz_trazabilidad.md) | Trazabilidad entre requisitos y casos de uso |
| [`base_datos.md`](especificacion/base_datos.md) | Especificación de la base de datos |
| [`design.md`](especificacion/design.md) | Diseño técnico |
