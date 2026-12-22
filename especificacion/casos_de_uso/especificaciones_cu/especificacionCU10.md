# CU-10. Ver el mapa de la casa

## Identificación
- **Actor principal:** ACT-01
- **Actores secundarios:** ACT-02
- **Objetivo:** Entender de un vistazo dónde hay movimiento
- **Versión:** 1.2.0
- **Requisitos relacionados:** RF-18, RNF-01, RNF-04, RNF-16, RNF-28, RES-01, RES-02, RES-21, RES-23, RES-24, RES-25, RES-31

## Precondiciones
- El residente ha iniciado sesión (CU-13).
- El administrador ha colocado al menos una habitación en el plano.

## Disparador
El residente abre el mapa.

## Flujo principal
1. El residente abre el mapa.
2. El sistema muestra el plano con el estado de cada habitación cubierta.
3. El sistema actualiza los estados sin que el residente recargue la página.

## Flujos alternativos y excepciones
### A1. Colocar habitaciones (desde el paso 1)
1. El administrador abre la configuración y coloca o ajusta una habitación en el plano.
2. El sistema guarda su posición.
3. Vuelve al paso 2.

### A2. No hay habitaciones colocadas (desde el paso 2)
1. El sistema lo indica y, si el usuario es administrador, ofrece el flujo A1.
2. Finaliza.

### A3. El mapa falla (desde los pasos 2 o 3)
1. El sistema muestra «No disponible» en el mapa; CU-03 sigue funcionando.
2. Finaliza.

## Reglas de presentación
- Usa los mismos estados y textos que CU-03.
- Las habitaciones sin sensor se dibujan como «Sin cobertura».
- El mapa no sugiere una posición dentro de la habitación.

## Postcondiciones
- Sin cambios, salvo en A1, donde se guarda la posición.

## Criterios de aceptación
- Un cambio de estado se ve en el mapa en menos de 3 s.
- El mapa y CU-03 muestran siempre el mismo estado.
- Un error en el mapa no impide usar CU-03 ni CU-04.
