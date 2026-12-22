# CU-12. Consultar el número de personas

## Identificación
- **Actor principal:** ACT-01
- **Actores secundarios:** ninguno
- **Objetivo:** Saber cuántas personas hay en las habitaciones cubiertas
- **Versión:** 1.4.0
- **Requisitos relacionados:** RF-21, RNF-04, RNF-14, RNF-28, RES-01, RES-02, RES-03, RES-05, RES-17, RES-23, RES-24, RES-25, RES-31

## Precondiciones
- El residente ha iniciado sesión (CU-13).
- El componente de conteo está activado.

## Disparador
El residente abre el panel.

## Flujo principal
1. El residente abre el panel.
2. El sistema muestra la última estimación y su hora.

## Flujos alternativos y excepciones
### A1. No hay estimación reciente (desde el paso 2)
1. El sistema muestra «Sin estimación».
2. Finaliza.

### A2. El componente de conteo falla o está desactivado (desde el paso 2)
1. El sistema omite el dato y mantiene el resto del panel.
2. Finaliza.

## Reglas de presentación
- El número se presenta como una estimación.
- Es un total de las habitaciones cubiertas: no se desglosa por habitación.

## Postcondiciones
- No modifica el estado del sistema.

## Criterios de aceptación
- Acierta al menos 7 de cada 10 pruebas, con entre 0 y 3 personas.
- Con el conteo desactivado, CU-03 y CU-04 funcionan igual.
