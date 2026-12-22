# Catálogo de casos de uso

## Actores

| ID | Nombre | Descripción |
|---|---|---|
| ACT-01 | Residente | Persona que vive en la casa, consulta el panel y recibe las alertas |
| ACT-02 | Administrador | Persona que configura el sistema, lo mantiene y experimenta con los datos |
| ACT-03 | Sensor | Placa ESP32-C6, o su simulación, que envía datos al sistema |
| ACT-04 | Servicio de notificaciones | Sistema externo que hace llegar las alertas al móvil `[por definir]` |

Residente y administrador pueden ser la misma persona. Cada cuenta del panel tiene uno de los dos papeles, y el administrador puede hacer también todo lo que hace el residente.

## Casos de uso

| ID | Título | Actores | Objetivo | Versión |
|---|---|---|---|---|
| [CU-01](especificaciones_cu/especificacionCU01.md) | Registrar movimiento | ACT-03 | Que cada movimiento detectado quede registrado con su inicio y su fin | 0.2.0 |
| [CU-02](especificaciones_cu/especificacionCU02.md) | Comunicar el estado del sensor | ACT-03 | Que el sistema sepa en todo momento si puede confiar en los datos del sensor | 0.2.0 |
| [CU-03](especificaciones_cu/especificacionCU03.md) | Consultar el estado actual | ACT-01 | Saber en qué habitaciones hay movimiento en este momento | 1.0.0 |
| [CU-04](especificaciones_cu/especificacionCU04.md) | Consultar el histórico | ACT-01 | Revisar la actividad de un periodo | 1.0.0 |
| [CU-05](especificaciones_cu/especificacionCU05.md) | Gestionar habitaciones y sensores | ACT-02 | Que el sistema refleje qué sensor hay en cada habitación | 0.2.0 |
| [CU-06](especificaciones_cu/especificacionCU06.md) | Simular sensores | ACT-02 | Probar el servidor sin placas | 0.2.0 |
| [CU-07](especificaciones_cu/especificacionCU07.md) | Consultar la salud del sistema | ACT-02 | Localizar qué parte del sistema falla | 1.0.0 |
| [CU-08](especificaciones_cu/especificacionCU08.md) | Grabar una sesión | ACT-02, ACT-03 | Guardar todo lo que ocurre en un periodo, sabiendo en qué situación y con qué configuración | 0.3.0 |
| [CU-09](especificaciones_cu/especificacionCU09.md) | Revisar sesiones | ACT-02 | Entender lo que ocurrió en una sesión y compararla con otra | 0.3.0 |
| [CU-10](especificaciones_cu/especificacionCU10.md) | Ver el mapa de la casa | ACT-01, ACT-02 | Entender de un vistazo dónde hay movimiento | 1.2.0 |
| [CU-11](especificaciones_cu/especificacionCU11.md) | Alertar de una caída | ACT-03, ACT-01, ACT-04 | Que el residente se entere de una caída y pueda reaccionar | 1.3.0 |
| [CU-12](especificaciones_cu/especificacionCU12.md) | Consultar el número de personas | ACT-01 | Saber cuántas personas hay en las habitaciones cubiertas | 1.4.0 |
| [CU-13](especificaciones_cu/especificacionCU13.md) | Iniciar sesión | ACT-01, ACT-02 | Entrar al panel sin que lo pueda hacer nadie ajeno a la casa | 0.2.0 |
| [CU-14](especificaciones_cu/especificacionCU14.md) | Gestionar cuentas | ACT-02 | Decidir quién puede entrar al panel | 0.2.0 |
| [CU-15](especificaciones_cu/especificacionCU15.md) | Observar el análisis en vivo | ACT-02, ACT-03 | Entender cómo se llega de la señal a la conclusión | 0.3.0 |

«Sesión» tiene dos significados: la de **grabación** (CU-08, CU-09) y la de **acceso** al panel (CU-13). Son independientes.
