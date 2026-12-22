# CU-15. Observar el análisis en vivo

## Identificación
- **Actor principal:** ACT-02
- **Actores secundarios:** ACT-03
- **Objetivo:** Entender cómo se llega de la señal a la conclusión
- **Versión:** 0.3.0
- **Requisitos relacionados:** RF-24, RF-26, RF-27, RF-30, RNF-04, RNF-16, RNF-17, RNF-26, RNF-27, RNF-28, RES-01, RES-12, RES-13, RES-15, RES-16, RES-17, RES-23, RES-24, RES-25, RES-27, RES-28, RES-29, RES-31

## Precondiciones
- El administrador ha iniciado sesión en el panel (CU-13).
- Hay al menos un sensor conectado.

## Disparador
El administrador abre el laboratorio.

## Flujo principal
1. El administrador abre el laboratorio y elige un sensor.
2. El sistema muestra los algoritmos disponibles para ese sensor.
3. El administrador elige un algoritmo.
4. El sensor envía sus datos.
5. El sistema muestra y actualiza en vivo cuatro etapas:
   1. **Lectura:** lo que llega del sensor.
   2. **Análisis:** los valores intermedios que calcula el algoritmo.
   3. **Decisión:** el valor final frente al umbral y los demás parámetros.
   4. **Conclusión:** el resultado y desde cuándo se mantiene.

## Flujos alternativos y excepciones
### A1. El algoritmo es ESPectre (desde el paso 5)
1. El sistema muestra la puntuación, el umbral y el resultado, e indica que el análisis se hace dentro de la placa y no se puede ver.
2. Vuelve al paso 5.

### A2. Pausar (desde el paso 5)
1. El administrador pausa la vista.
2. El sistema congela las gráficas para examinarlas, sin detener el análisis.
3. Al reanudar, vuelve al paso 5 con los datos actuales.

### A3. Grabar lo que se observa (desde el paso 5)
1. El administrador pide grabar.
2. Deriva a CU-08.

### A4. Dejan de llegar datos (desde el paso 5)
1. El sistema indica qué etapa ha dejado de actualizarse y desde cuándo.
2. Cuando vuelven, continúa en el paso 5.

## Reglas de presentación
- Las etapas se presentan en orden, cada una con una frase que explica qué hace.
- El umbral se dibuja sobre la misma gráfica que el valor con el que se compara.
- Se indica si los datos son de un sensor simulado (`sim-`).
- El algoritmo propio de movimiento se señala como experimental.

## Postcondiciones
- No modifica el estado del sistema.

## Criterios de aceptación
- Un cambio simulado en la señal se ve en menos de 1 s.
- Con el algoritmo propio de movimiento se ven las cuatro etapas; con ESPectre, el aviso de A1.
- La conclusión mostrada coincide con la publicada por el algoritmo.
- El algoritmo propio de movimiento no crea eventos en `eventos.db`.
- Con `analisis` parado se siguen viendo las lecturas.
- Abrir o cerrar el laboratorio no cambia los eventos registrados.
- Una cuenta de residente no puede abrir esta sección.
