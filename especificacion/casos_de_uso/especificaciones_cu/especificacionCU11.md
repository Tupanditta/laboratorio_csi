# CU-11. Alertar de una caída

## Identificación
- **Actor principal:** ACT-03
- **Actores secundarios:** ACT-01, ACT-04
- **Objetivo:** Que el residente se entere de una caída y pueda reaccionar
- **Versión:** 1.3.0
- **Requisitos relacionados:** RF-19, RF-20, RNF-11, RNF-12, RNF-13, RES-05, RES-12, RES-16, RES-17, RES-18, RES-19

## Precondiciones
- Hay una sola persona en casa.
- El canal de aviso al móvil está configurado.

## Disparador
El sensor envía datos que corresponden a una caída.

## Flujo principal
1. El sensor envía los datos.
2. El sistema reconoce una caída y la registra.
3. El sistema crea una alerta y la entrega al servicio de notificaciones.
4. El servicio de notificaciones la muestra en el móvil del residente.
5. El sistema marca la alerta como `enviada`.

## Flujos alternativos y excepciones
### A1. El movimiento no es una caída (desde el paso 2)
1. El sistema no crea ninguna alerta.
2. Finaliza.

### A2. Falla el envío (desde el paso 3)
1. El sistema deja la alerta `pendiente` y reintenta.
2. Si agota los reintentos `[por definir]`, la marca como `fallida` y lo muestra en CU-07.
3. Finaliza.

### A3. El módulo de alertas estaba parado (desde el paso 3)
1. Al arrancar, el sistema recibe las caídas pendientes.
2. El sistema envía las recientes `[antigüedad por definir]`, con la hora real de la caída.
3. Finaliza.

## Reglas de presentación
- La alerta indica habitación y hora, sin nombres ni dirección.
- El sistema no se presenta como un dispositivo médico ni de emergencias.

## Postcondiciones
- La caída y su alerta quedan registradas.

## Criterios de aceptación
- Una caída simulada genera exactamente una alerta, en menos de 10 s.
- Sentarse, agacharse o tumbarse en la cama no genera alerta.
- Si falla el primer envío, se reintenta sin duplicar la alerta.
- Un fallo del servicio de notificaciones no afecta a CU-01.
