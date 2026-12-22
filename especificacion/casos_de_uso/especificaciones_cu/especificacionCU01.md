# CU-01. Registrar movimiento

## Identificación
- **Actor principal:** ACT-03
- **Actores secundarios:** ninguno
- **Objetivo:** Que cada movimiento detectado quede registrado con su inicio y su fin
- **Versión:** 0.2.0
- **Requisitos relacionados:** RF-01, RF-02, RF-12, RF-17, RNF-02, RNF-03, RNF-06, RNF-07, RNF-08, RNF-09, RNF-10, RNF-15, RES-01, RES-03, RES-04, RES-06, RES-07, RES-08, RES-09, RES-10, RES-11, RES-12, RES-13, RES-14, RES-15, RES-16, RES-17, RES-18, RES-20, RES-22

## Precondiciones
- El sensor está conectado al broker con sus credenciales.
- El sensor ha terminado de calibrar.

## Disparador
El sensor comunica que ha empezado un movimiento.

## Flujo principal
1. El sensor comunica el inicio del movimiento.
2. El sistema marca el sensor como «con movimiento» y abre un evento con la hora de recepción.
3. El sensor envía puntuaciones mientras dura el movimiento.
4. El sistema actualiza la puntuación media y máxima del evento.
5. El sensor comunica el fin del movimiento.
6. El sistema cierra el evento con motivo `normal` y marca el sensor como «sin movimiento».
7. Desde la versión 1.1.0, el sistema clasifica la intensidad del evento cerrado.

## Flujos alternativos y excepciones
### A1. El sensor se desconecta o empieza a calibrar (desde el paso 3)
1. El sistema cierra el evento con motivo `sin_conexion` o `calibracion`.
2. El sistema marca el movimiento como «desconocido».
3. Finaliza.

### A2. Mensaje inválido (desde los pasos 1, 3 o 5)
1. El sistema descarta el mensaje y lo anota en el registro.
2. Vuelve al paso en que estaba.

### A3. La base de datos no admite escrituras (desde los pasos 2, 4 o 6)
1. El sistema conserva los cambios en memoria y reintenta.
2. Cuando la base responde, los guarda en orden con su hora original.
3. Vuelve al paso en que estaba.

### A4. El servicio se reinicia o recupera la conexión con el broker (desde el paso 3)
1. El sistema recibe el último valor retenido del sensor.
2. El sistema continúa, abre o cierra el evento según la tabla de mensajes retenidos de `base_datos.md`.
3. Vuelve al paso 3 si el movimiento sigue; si no, finaliza.

### A5. Falla la clasificación de intensidad (desde el paso 7)
1. El sistema conserva el evento sin intensidad.
2. Finaliza.

## Reglas de presentación
- No tiene interfaz propia: el resultado se ve en CU-03 y CU-04.

## Postcondiciones
- Hay un evento cerrado con sensor, inicio, fin, motivo y puntuaciones.

## Criterios de aceptación
- Un inicio y un fin producen exactamente un evento, con motivo `normal`.
- Dos mensajes de inicio seguidos no crean dos eventos.
- Si el sensor se desconecta durante un movimiento, el evento se cierra con `sin_conexion`.
- Un valor retenido `ON` sin evento en curso abre un evento con el inicio marcado como estimado.
- Un mensaje inválido no crea eventos ni detiene el servicio.
- Con la base bloqueada durante 60 s no se pierde ningún evento.
- Con `panel`, `analisis`, `captura` y `alertas` parados se siguen registrando eventos.
