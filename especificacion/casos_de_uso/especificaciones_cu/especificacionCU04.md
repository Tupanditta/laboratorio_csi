# CU-04. Consultar el histórico

## Identificación
- **Actor principal:** ACT-01
- **Actores secundarios:** ninguno
- **Objetivo:** Revisar la actividad de un periodo
- **Versión:** 1.0.0
- **Requisitos relacionados:** RF-03, RF-10, RF-12, RF-17, RNF-04, RNF-19, RNF-28, RES-13, RES-14, RES-21, RES-23, RES-24, RES-25, RES-31

## Precondiciones
- El residente ha iniciado sesión (CU-13).

## Disparador
El residente abre la sección de histórico.

## Flujo principal
1. El residente abre el histórico.
2. El sistema muestra los eventos de las últimas 24 h, del más reciente al más antiguo.
3. El residente elige habitación y periodo.
4. El sistema muestra los eventos que cumplen el filtro.

## Flujos alternativos y excepciones
### A1. No hay eventos (desde los pasos 2 o 4)
1. El sistema indica que no hay eventos y señala si hubo intervalos sin datos.
2. Vuelve al paso 3.

### A2. Periodo no válido (desde el paso 3)
1. El sistema indica que el inicio debe ser anterior al fin.
2. Vuelve al paso 3.

### A3. El histórico no está disponible (desde los pasos 2 o 4)
1. El sistema muestra «No disponible» en esta sección.
2. Finaliza.

## Reglas de presentación
- Cada evento muestra habitación, inicio, fin o «en curso», y duración, en hora local.
- Los inicios estimados y los cierres no normales se señalan.
- Los intervalos sin datos se distinguen de los intervalos sin movimiento.
- Un sensor sin habitación en ese momento aparece como «Sin asignar».

## Postcondiciones
- No modifica el estado del sistema.

## Criterios de aceptación
- El filtro devuelve solo eventos de la habitación y el periodo elegidos.
- Tras mover un sensor, los eventos anteriores siguen en la habitación original.
- Un intervalo de desconexión aparece como «sin datos».
- Un periodo de 30 días se muestra en menos de 2 s con un año de eventos guardados.
- Los eventos que superan el periodo de conservación no aparecen.
