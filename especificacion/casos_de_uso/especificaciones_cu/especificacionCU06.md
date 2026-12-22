# CU-06. Simular sensores

## Identificación
- **Actor principal:** ACT-02
- **Actores secundarios:** ninguno
- **Objetivo:** Probar el servidor sin placas
- **Versión:** 0.2.0
- **Requisitos relacionados:** RF-08, RNF-02, RNF-15, RNF-17, RES-10, RES-12, RES-13, RES-15

## Precondiciones
- El broker está en marcha.
- El simulador tiene sus propias credenciales.

## Disparador
El administrador inicia el simulador con un escenario.

## Flujo principal
1. El administrador elige el escenario y el número de sensores.
2. El sistema conecta los sensores simulados y publica mensajes con el mismo formato que los reales.
3. El sistema muestra qué está simulando.
4. El administrador detiene la simulación.
5. El sistema desconecta los sensores simulados.

## Flujos alternativos y excepciones
### A1. El broker no está disponible (desde el paso 2)
1. El sistema indica el error.
2. Finaliza.

### A2. Escenario no válido (desde el paso 1)
1. El sistema muestra los escenarios disponibles.
2. Vuelve al paso 1.

### A3. El identificador coincide con un sensor real (desde el paso 1)
1. El sistema rechaza el identificador: los simulados empiezan siempre por `sim-`.
2. Vuelve al paso 1.

## Reglas de presentación
- Escenarios mínimos: movimiento normal, habitación tranquila, calibración, desconexión repentina, mensajes inválidos, valores retenidos y CSI en bruto sintético.
- El CSI sintético sirve para probar el funcionamiento, no la calidad de los algoritmos.
- Se usa desde la línea de órdenes; no tiene pantalla en el panel.

## Postcondiciones
- Los eventos simulados quedan registrados con sensores `sim-`, distinguibles de los reales.

## Criterios de aceptación
- Con dos sensores simulados, sus eventos aparecen en `eventos.db`.
- Cada escenario mínimo se puede ejecutar por separado.
- El escenario de desconexión provoca el flujo A1 de CU-01.
- Ningún otro módulo contiene código específico para datos simulados.
