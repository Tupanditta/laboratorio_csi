# CU-09. Revisar sesiones

## Identificación
- **Actor principal:** ACT-02
- **Actores secundarios:** ninguno
- **Objetivo:** Entender lo que ocurrió en una sesión y compararla con otra
- **Versión:** 0.3.0
- **Requisitos relacionados:** RF-14, RF-15, RF-16, RF-24, RF-28, RF-29, RF-31, RNF-04, RNF-17, RNF-28, RES-09, RES-13, RES-14, RES-20, RES-23, RES-24, RES-25, RES-28, RES-30, RES-31

## Precondiciones
- El administrador ha iniciado sesión en el panel (CU-13).
- Hay al menos una sesión guardada.

## Disparador
El administrador abre la sección de sesiones.

## Flujo principal
1. El administrador abre la lista de sesiones.
2. El sistema muestra nombre, fecha, duración, estado, etiquetas y carpetas de cada una.
3. El administrador filtra por carpeta o por etiquetas y elige una sesión.
4. El sistema muestra su configuración y, en una misma línea de tiempo, las lecturas, los pasos de los algoritmos y sus conclusiones.
5. El administrador se desplaza por la línea de tiempo.
6. El sistema muestra los valores del instante elegido.

## Flujos alternativos y excepciones
### A1. Comparar dos sesiones (desde el paso 3)
1. El administrador elige dos sesiones.
2. El sistema las muestra alineadas desde su inicio y señala las diferencias de etiquetas y configuración.
3. Finaliza.

### A2. Corregir los datos descriptivos (desde el paso 4)
1. El administrador cambia el nombre, las notas o las etiquetas.
2. El sistema guarda el cambio, siempre que quede una etiqueta de situación.
3. Vuelve al paso 4.

### A3. Eliminar la sesión (desde el paso 4)
1. El administrador pide eliminarla.
2. El sistema pide confirmación y, si se acepta, borra la sesión y todos sus datos. No permite eliminar una sesión en curso.
3. Finaliza.

### A4. Formato de datos desconocido (desde el paso 4)
1. El sistema indica qué parte no puede leer y muestra el resto.
2. Vuelve al paso 5.

### A5. El módulo de grabación no funciona (desde los pasos 2 o 4)
1. El sistema permite consultar las sesiones, pero no corregirlas, eliminarlas ni organizarlas en carpetas.
2. Vuelve al paso en que estaba.

### A6. Guardar sesiones en carpetas (desde los pasos 3 o 4)
1. El administrador elige una o varias sesiones.
2. El sistema muestra las carpetas y en cuáles están ya.
3. El administrador marca o desmarca las que quiera, y puede crear una nueva.
4. El sistema guarda solo los cambios. Una sesión puede quedar en varias carpetas o en ninguna.
5. Vuelve al paso en que estaba.

### A7. Gestionar las carpetas (desde el paso 3)
1. El administrador crea una carpeta, le cambia el nombre o la elimina.
2. El sistema guarda el cambio. Antes de eliminar pide confirmación, y las sesiones de la carpeta se conservan.
3. Vuelve al paso 3.

### A8. Nombre de carpeta repetido (desde A6 o A7)
1. El sistema indica que ya existe, sin distinguir mayúsculas de minúsculas, y no guarda el cambio.
2. Vuelve al paso en que se escribió el nombre.

## Reglas de presentación
- Se ve igual que CU-15, para poder comparar lo grabado con lo que se observa en vivo.
- Los datos perdidos se ven como huecos, sin unirlos con una línea.
- Al comparar puntuaciones de algoritmos o versiones distintos, se avisa de que pueden usar escalas diferentes.

## Postcondiciones
- Sin cambios, salvo en A2, A3, A6 y A7.

## Criterios de aceptación
- El filtro por etiqueta devuelve solo las sesiones que la tienen.
- Una sesión guardada en dos carpetas aparece en ambas, y sus datos no se duplican.
- Eliminar una carpeta no elimina ninguna sesión, y eliminar una sesión la quita de todas sus carpetas.
- No puede haber dos carpetas con el mismo nombre.
- Los datos de una sesión se pueden leer también desde Python.
- Al comparar dos sesiones con distinta antena, el sistema señala esa diferencia.
- Eliminar una sesión borra todos sus datos y no afecta a las demás ni a los eventos.
- La configuración y los datos grabados no se pueden modificar.
