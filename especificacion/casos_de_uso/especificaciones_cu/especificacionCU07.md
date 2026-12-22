# CU-07. Consultar la salud del sistema

## Identificación
- **Actor principal:** ACT-02
- **Actores secundarios:** ninguno
- **Objetivo:** Localizar qué parte del sistema falla
- **Versión:** 1.0.0
- **Requisitos relacionados:** RF-03, RF-11, RF-24, RNF-02, RNF-03, RNF-04, RNF-05, RNF-28, RES-12, RES-13, RES-16, RES-21, RES-22, RES-23, RES-24, RES-25, RES-31

## Precondiciones
- El administrador ha iniciado sesión (CU-13).

## Disparador
El administrador abre la sección de salud.

## Flujo principal
1. El administrador abre la sección de salud.
2. El sistema muestra el estado del broker, de cada módulo y de cada sensor, con la hora de su última señal.

## Flujos alternativos y excepciones
### A1. Un módulo no da señal (desde el paso 2)
1. El sistema lo muestra como «Caído» e indica qué funciones quedan afectadas.
2. Finaliza.

### A2. El broker no está disponible (desde el paso 2)
1. El sistema muestra el broker como «Caído» y los módulos como «Desconocido».
2. Finaliza.

## Reglas de presentación
- Estados posibles: «Funciona», «Caído» y «Desconocido», con texto además del color.
- Los módulos de versiones aún no instaladas no se muestran.

## Postcondiciones
- No modifica el estado del sistema.

## Criterios de aceptación
- Al parar un módulo, aparece como «Caído» y los demás como «Funciona».
- Con el broker parado, la sección sigue abriendo.
- Una cuenta de residente no puede abrir esta sección.
- Un módulo terminado a la fuerza vuelve a «Funciona» en menos de 30 s.
