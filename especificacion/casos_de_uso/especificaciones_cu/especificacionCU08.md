# CU-08. Grabar una sesión

## Identificación
- **Actor principal:** ACT-02
- **Actores secundarios:** ACT-03
- **Objetivo:** Guardar todo lo que ocurre en un periodo, sabiendo en qué situación y con qué configuración
- **Versión:** 0.3.0
- **Requisitos relacionados:** RF-13, RF-14, RF-24, RF-28, RF-31, RNF-17, RNF-18, RNF-27, RNF-28, RES-06, RES-07, RES-10, RES-11, RES-12, RES-13, RES-14, RES-15, RES-20, RES-22, RES-23, RES-24, RES-25, RES-27, RES-30, RES-31

## Precondiciones
- El administrador ha iniciado sesión en el panel (CU-13).
- Hay al menos un sensor registrado y conectado.

## Disparador
El administrador pide grabar una sesión.

## Flujo principal
1. El administrador indica el nombre, los sensores, la distancia al router y las notas.
2. El administrador elige o crea las etiquetas: al menos una de situación y, si quiere, de configuración. También puede elegir en qué carpetas se guarda.
3. El sistema copia la configuración de los sensores y de los algoritmos, y empieza a grabar.
4. El sensor envía sus datos.
5. El sistema guarda las lecturas, el CSI en bruto disponible y los resultados de los algoritmos, y muestra la duración y los datos recibidos y perdidos.
6. El administrador detiene la grabación.
7. El sistema marca la sesión como `completa`.

## Flujos alternativos y excepciones
### A1. Falta una etiqueta de situación (desde el paso 2)
1. El sistema lo indica y no empieza a grabar.
2. Vuelve al paso 2.

### A2. Ya hay una sesión en curso (desde el paso 1)
1. El sistema la muestra y ofrece detenerla.
2. Finaliza.

### A3. Ningún sensor elegido está conectado (desde el paso 3)
1. El sistema lo indica y no crea la sesión.
2. Finaliza.

### A4. No hay sensor de laboratorio (desde el paso 3)
1. El sistema avisa de que la sesión no tendrá CSI en bruto.
2. Vuelve al paso 4.

### A5. El módulo de análisis no funciona (desde el paso 5)
1. El sistema sigue grabando lecturas y CSI, y avisa de que faltan los resultados.
2. Vuelve al paso 5.

### A6. Se reinicia el servicio de grabación (desde el paso 5)
1. El sistema conserva lo recibido y marca la sesión como `interrumpida`.
2. Finaliza.

### A7. Queda poco espacio en disco (desde los pasos 3 o 5)
1. Con menos del 10 % libre, el sistema no empieza a grabar o detiene la sesión en curso como `interrumpida`.
2. El sistema indica el motivo.
3. Finaliza.

## Reglas de presentación
- Mientras se graba, se ve un aviso en `laboratorio` y en `sesiones`.
- Al escribir una etiqueta se proponen las existentes, para no crear duplicadas.
- Si se empieza desde una carpeta, esa carpeta aparece ya elegida.

## Postcondiciones
- La sesión, sus etiquetas, sus carpetas, su configuración y sus datos quedan guardados en `captura.db`.

## Criterios de aceptación
- Una sesión de 10 min termina `completa` con menos del 1 % de datos perdidos.
- No se puede grabar sin una etiqueta de situación.
- Se puede grabar sin elegir ninguna carpeta, y una sesión grabada con dos carpetas elegidas aparece en ambas.
- Cambiar la antena de un sensor después de grabar no cambia la que consta en la sesión.
- Cerrar el navegador no detiene la grabación.
- Una sesión interrumpida conserva los datos ya recibidos.
- Con `analisis` parado, la sesión guarda las lecturas y el CSI.
- Durante una grabación, CU-01 registra los mismos eventos que sin ella.
