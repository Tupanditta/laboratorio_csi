# CU-03. Consultar el estado actual

## Identificación
- **Actor principal:** ACT-01
- **Actores secundarios:** ninguno
- **Objetivo:** Saber en qué habitaciones hay movimiento en este momento
- **Versión:** 1.0.0
- **Requisitos relacionados:** RF-02, RF-09, RF-17, RNF-01, RNF-04, RNF-05, RNF-16, RNF-28, RES-01, RES-02, RES-13, RES-14, RES-21, RES-23, RES-24, RES-25, RES-31

## Precondiciones
- Hay al menos una habitación con un sensor asignado.
- El residente ha iniciado sesión (CU-13).

## Disparador
El residente abre el panel.

## Flujo principal
1. El residente abre el panel.
2. El sistema muestra cada habitación cubierta con su estado y desde cuándo.
3. El sistema actualiza los estados sin que el residente recargue la página.

## Flujos alternativos y excepciones
### A1. No hay habitaciones con sensor (desde el paso 2)
1. El sistema lo indica y ofrece ir a CU-05.
2. Finaliza.

### A2. Sensor sin conexión o calibrando (desde el paso 2)
1. El sistema muestra «Sin datos» o «Calibrando» en esa habitación.
2. Vuelve al paso 3.

### A3. Los datos de estado no están disponibles (desde los pasos 2 o 3)
1. El sistema muestra «No disponible» en la sección de estado y mantiene el resto del panel.
2. El sistema reintenta; al recuperarse, vuelve al paso 2.

## Reglas de presentación
- Estados posibles: «Movimiento», «Sin movimiento», «Calibrando» y «Sin datos», siempre con texto o icono además del color.
- «Sin movimiento» no se presenta como «vacía».
- Si una habitación tiene varios sensores, hay movimiento si lo detecta alguno; solo hay «Sin movimiento» si todos dan datos.
- La intensidad se muestra desde la versión 1.1.0; si falta, se omite sin dar error.

## Postcondiciones
- No modifica el estado del sistema.

## Criterios de aceptación
- Un movimiento simulado aparece en menos de 3 s sin recargar.
- Un sensor desconectado se muestra como «Sin datos».
- Una habitación sin sensor no aparece con estado.
- Sin `eventos.db`, el panel abre y la sección muestra «No disponible».
