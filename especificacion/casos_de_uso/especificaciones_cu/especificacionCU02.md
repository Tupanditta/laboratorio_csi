# CU-02. Comunicar el estado del sensor

## Identificación
- **Actor principal:** ACT-03
- **Actores secundarios:** ninguno
- **Objetivo:** Que el sistema sepa en todo momento si puede confiar en los datos del sensor
- **Versión:** 0.2.0
- **Requisitos relacionados:** RF-02, RF-03, RF-07, RNF-05, RNF-06, RNF-15, RES-06, RES-07, RES-10, RES-15

## Precondiciones
- El sensor tiene credenciales del broker.

## Disparador
El sensor se conecta, se desconecta o cambia su estado de calibración.

## Flujo principal
1. El sensor se conecta y comunica que está en línea.
2. El sistema lo marca como conectado y registra la incidencia.
3. El sensor comunica que empieza a calibrar.
4. El sistema lo marca como «calibrando», con movimiento «desconocido».
5. El sensor comunica que ha terminado de calibrar.
6. El sistema registra el fin de la calibración y vuelve a aceptar sus datos de movimiento.

## Flujos alternativos y excepciones
### A1. El sensor deja de responder (desde cualquier paso)
1. El broker comunica la desconexión del sensor.
2. El sistema lo marca como desconectado y registra la incidencia.
3. Finaliza.

### A2. Sensor no registrado (desde el paso 1)
1. El sistema guarda su estado igualmente y lo muestra como no registrado en CU-05.
2. Vuelve al paso 2.

### A3. Credenciales incorrectas (desde el paso 1)
1. El broker rechaza la conexión.
2. Finaliza.

### A4. Se pierde el broker (desde cualquier paso)
1. El sistema trata a todos los sensores como desconectados e intenta reconectar.
2. Al recuperar la conexión, vuelve al paso 2 con el estado que comunique cada sensor.

## Reglas de presentación
- No tiene interfaz propia: el resultado se ve en CU-03, CU-05 y CU-07.

## Postcondiciones
- El último estado del sensor y sus incidencias quedan guardados.

## Criterios de aceptación
- Al cortar la alimentación de un sensor, consta como desconectado en menos de 30 s.
- Durante la calibración, el movimiento es «desconocido», no «sin movimiento».
- Un sensor no registrado aparece en CU-05.
- Una conexión sin credenciales válidas se rechaza.
- La desconexión de un sensor no altera el estado de los demás.
