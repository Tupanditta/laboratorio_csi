# CU-05. Gestionar habitaciones y sensores

## Identificación
- **Actor principal:** ACT-02
- **Actores secundarios:** ninguno
- **Objetivo:** Que el sistema refleje qué sensor hay en cada habitación
- **Versión:** 0.2.0
- **Requisitos relacionados:** RF-04, RF-05, RF-06, RF-07, RF-24, RNF-28, RES-02, RES-03, RES-06, RES-12, RES-14, RES-21, RES-23, RES-24, RES-25, RES-31

## Precondiciones
- El administrador ha iniciado sesión (CU-13).

## Disparador
El administrador abre la sección de configuración.

## Flujo principal
1. El administrador abre la configuración.
2. El sistema muestra las habitaciones, los sensores registrados y los no registrados que envían datos.
3. El administrador crea una habitación.
4. El sistema la guarda y la añade a la lista.
5. El administrador registra un sensor con su nombre, uso y antena.
6. El sistema lo guarda y lo añade a la lista.
7. El administrador asigna el sensor a la habitación.
8. El sistema guarda la asignación con la hora actual.

## Flujos alternativos y excepciones
### A1. Editar o desactivar un elemento (desde el paso 2)
1. El administrador cambia o desactiva una habitación o un sensor.
2. El sistema guarda el cambio, conserva el histórico y, si lo desactiva, cierra su asignación.
3. Finaliza.

### A2. Nombre o identificador repetido (desde los pasos 3 o 5)
1. El sistema indica qué dato está repetido y no guarda nada.
2. Vuelve al paso 3 o 5.

### A3. El sensor ya está asignado (desde el paso 7)
1. El sistema pide confirmar el traslado.
2. Si se confirma, cierra la asignación anterior y crea la nueva; si no, no cambia nada.
3. Finaliza.

### A4. No se puede leer el estado de los sensores (desde el paso 2)
1. El sistema avisa de que no puede mostrar los no registrados y permite el resto de acciones.
2. Vuelve al paso 3.

## Reglas de presentación
- Los sensores no registrados se muestran aparte, con la acción de registrarlos.
- No se ofrece borrar: solo desactivar.

## Postcondiciones
- Las habitaciones, los sensores y las asignaciones quedan guardados en `casa.db`.

## Criterios de aceptación
- Un sensor registrado y asignado aparece en su habitación en CU-03.
- No se pueden crear dos habitaciones con el mismo nombre.
- Un sensor nunca tiene dos asignaciones vigentes.
- Trasladar un sensor no cambia los eventos anteriores.
- Una cuenta de residente no puede abrir la configuración ni guardar cambios en ella.
- Con `ingesta` parada, se pueden seguir gestionando habitaciones y sensores.
