# Restricciones

Límites que deben respetar el diseño, la implementación y el despliegue. Los requisitos están en [`requisitos.md`](requisitos.md) y el modelo de datos en [`base_datos.md`](base_datos.md).

## Alcance

- **RES-01. Solo movimiento:** El sistema detecta movimiento. No se garantiza detectar a una persona quieta, y la interfaz no puede presentar «sin movimiento» como «habitación vacía».
- **RES-02. Cobertura:** Solo se informa de las habitaciones que tienen un sensor asignado.
- **RES-03. Sin identificación:** El sistema no identifica a las personas ni guarda datos que permitan hacerlo. Las cuentas del panel no se relacionan con los movimientos detectados.
- **RES-04. Sin cámara ni audio:** No se usan cámaras, micrófonos ni sensores PIR.
- **RES-05. Límite funcional:** El alcance termina en la versión 1.4.0. Quedan excluidos contar personas por habitación, detectar caídas con varias personas en casa y localizar a alguien dentro de una habitación.

## Restricciones técnicas

- **RES-06. Sensores:** Los sensores son placas Seeed Studio XIAO ESP32-C6 en la banda de 2,4 GHz.
- **RES-07. Firmware:** La detección usa ESPHome con ESPectre. La captura en bruto usa ESP-IDF con `esp-csi`.
- **RES-08. Servicio propio:** La recepción, el almacenamiento, el panel y las alertas son desarrollo propio. No se usa Home Assistant.
- **RES-09. Lenguaje del servidor:** Los módulos del servidor se escriben en Python.
- **RES-10. MQTT:** Toda comunicación entre sensores y servidor, incluido el CSI en bruto, pasa por un broker MQTT.
- **RES-11. SQLite:** Todos los datos persistentes del servidor se guardan en SQLite.

## Restricciones de modularidad

- **RES-12. Módulos independientes:** Cada módulo de la tabla se ejecuta en su propio proceso, y se puede arrancar, parar y actualizar sin detener los demás.

| Módulo | Responsabilidad | Recibe datos de | Escribe en | Versión |
|---|---|---|---|---|
| `ingesta` | Convertir los mensajes de los sensores en estados y eventos | MQTT (sensores de detección) | `eventos.db`, MQTT interno | 0.2.0 |
| `simulador` | Imitar a los sensores de detección y al de laboratorio | Escenario elegido | MQTT (como un sensor) | 0.2.0 |
| `captura` | Grabar sesiones etiquetadas y convertir el CSI en bruto a mensajes internos | MQTT (sensor de laboratorio), MQTT interno | `captura.db`, MQTT interno | 0.3.0 |
| `panel` | Mostrar datos, gestionar habitaciones y sensores, y controlar el acceso | Todas las bases (solo lectura las ajenas), MQTT interno (salud, lecturas y trazas) | `casa.db`, `acceso.db`, MQTT interno (órdenes de grabación) | 0.2.0 (acceso y configuración), 1.0.0 (consulta) |
| `analisis` | Movimiento con algoritmo propio, intensidad, caídas y número de personas | MQTT interno (lecturas y CSI) | `analisis.db`, MQTT interno | 0.3.0 (movimiento), 1.1.0 (resto) |
| `alertas` | Enviar avisos al móvil | MQTT interno | `alertas.db` | 1.3.0 |

- **RES-13. Dependencias permitidas:** Los módulos solo se comunican por MQTT o leyendo la base de datos de otro. Ningún módulo importa código de otro ni lo llama directamente. Solo pueden compartir un paquete con las definiciones de los mensajes, sin lógica.
- **RES-14. Un solo escritor:** Cada archivo SQLite pertenece a un único módulo, el único que escribe en él y cambia su esquema. Los demás lo abren en modo solo lectura.
- **RES-15. Formato del sensor aislado:** Solo `ingesta` interpreta los mensajes de ESPectre, y solo `captura` los de CSI en bruto. El resto usa los mensajes internos, de modo que un cambio de firmware afecta a un único módulo.
- **RES-16. Mensajes internos versionados:** Los mensajes internos usan el prefijo `lab/v1/`. Un cambio incompatible exige un prefijo nuevo (`lab/v2/`).
- **RES-17. Algoritmos separados:** Dentro de `analisis`, el movimiento, la intensidad, las caídas y el conteo son componentes independientes que se activan o desactivan por separado.

- **RES-23. Panel dividido en secciones:** El panel es un solo proceso, dividido en las piezas de la tabla. Cada una tiene su propia carpeta.

| Pieza | Responsabilidad | Lee | Escribe | Caso de uso | Versión |
|---|---|---|---|---|---|
| `nucleo` | Arrancar, cargar las secciones, menú y captura de errores | — | — | Todos los del panel | 0.2.0 |
| `comun` | Piezas sin pantalla propia: cálculo del estado de una habitación, formato de fechas, gráficas y demás componentes visuales | `casa.db`, `eventos.db` | — | Todos los del panel | 0.2.0 |
| `acceso` | Inicio y cierre de sesión, cuentas y permisos | `acceso.db` | `acceso.db` | CU-13, CU-14 | 0.2.0 |
| `configuracion` | Habitaciones, sensores, asignaciones y posición en el plano | `casa.db`, `eventos.db` | `casa.db` | CU-05 | 0.2.0 |
| `estado` | Estado actual por habitación | Mediante `comun`; `analisis.db` | — | CU-03 | 1.0.0 |
| `historico` | Eventos pasados | `casa.db`, `eventos.db`, `analisis.db` | — | CU-04 | 1.0.0 |
| `salud` | Estado de módulos y sensores | MQTT interno, `eventos.db`, `alertas.db` | — | CU-07 | 1.0.0 |
| `laboratorio` | Lecturas, pasos y conclusiones en vivo | MQTT interno | — | CU-15 | 0.3.0 |
| `sesiones` | Grabar, etiquetar, organizar, revisar y comparar sesiones | `captura.db`, MQTT interno | Órdenes a `captura` | CU-08, CU-09 | 0.3.0 |
| `mapa` | Estado sobre el plano 2D | Mediante `comun`; `casa.db` | — | CU-10 | 1.2.0 |
| `personas` | Estimación del número de personas | `analisis.db` | — | CU-12 | 1.4.0 |

- **RES-24. Reglas entre secciones:** Una sección puede usar `comun`, pero nunca importar otra sección. `nucleo` comprueba la sesión y los permisos con `acceso` antes de llamar a cualquier otra. Quitar una sección, salvo `acceso`, no exige cambiar las demás.
- **RES-25. Misma estructura interna:** Cada sección separa en archivos distintos las rutas (qué se pide), la lógica (qué se decide), los datos (qué se lee o escribe) y las vistas (qué se muestra). Solo los archivos de datos contienen SQL.

- **RES-27. Los algoritmos explican sus pasos:** Cada algoritmo de `analisis` publica una traza con su nombre, versión, parámetros, valores intermedios y conclusión. El panel la muestra tal cual: nunca repite el cálculo. Un algoritmo no espera a que alguien reciba la traza.
- **RES-28. Límite de ESPectre:** ESPectre calcula dentro de la placa y solo publica la puntuación, el umbral y el resultado. De él se muestran esos datos, y la interfaz indica que los pasos internos no están disponibles. Solo se ven todos los pasos de los algoritmos propios.
- **RES-29. Resultados experimentales:** El algoritmo propio de movimiento no crea ni modifica eventos: sus conclusiones solo se ven en el laboratorio y en las sesiones.

> El broker es el único punto común a todos los módulos. Si cae, no entran datos nuevos, pero el panel debe seguir mostrando el histórico (RNF-04).

## Restricciones de datos y privacidad

- **RES-18. Datos en local:** Los datos se guardan y procesan en el servidor de casa. Lo único que puede salir es el texto de una alerta, sin nombres de personas ni dirección.
- **RES-19. Secretos:** Las credenciales se leen de variables de entorno o de archivos ignorados por Git.
- **RES-31. Interfaz sin recursos externos:** Las páginas del panel no cargan nada de otros servidores: el código, las letras, los iconos y los estilos se sirven desde el propio panel.
- **RES-20. Datos fuera del repositorio:** Los archivos de base de datos, las capturas y las copias de seguridad no se suben a Git.

- **RES-30. Etiquetas sin nombres:** Las etiquetas, los nombres y las notas de las sesiones, y los nombres de las carpetas, describen la situación («una persona andando»), nunca a la persona.

## Restricciones de conectividad y despliegue

- **RES-21. Sin exposición a Internet:** El panel solo es accesible por Tailscale, también desde casa. El broker solo es accesible desde la red local, donde están los sensores, y desde el propio servidor. Tener acceso a la red no exime de iniciar sesión en el panel.
- **RES-26. HTTPS con Tailscale:** El panel usa el nombre del servidor en Tailscale (`*.ts.net`) y el certificado que Tailscale obtiene para él. Todo dispositivo que abra el panel debe tener Tailscale instalado y pertenecer a la red del propietario o estar invitado a ella.
- **RES-22. Servidor:** Todos los módulos deben funcionar a la vez en el Dell Latitude E6410 con Ubuntu Server.
