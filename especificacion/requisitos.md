# Requisitos

Requisitos funcionales y no funcionales. Los límites técnicos están en [`restricciones.md`](restricciones.md).

El **origen** indica la versión de la hoja de ruta en la que se entrega cada requisito. Los requisitos hasta la versión 1.0.0 están confirmados. Los de la 1.1.0 en adelante siguen como *Propuesto* hasta tener datos reales.

## Requisitos funcionales

### RF-01. Registrar eventos de movimiento
- **Descripción:** El sistema debe registrar cuándo empieza y cuándo termina cada movimiento detectado por un sensor, para disponer de un histórico.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RF-02. Distinguir la falta de datos
- **Descripción:** El sistema debe distinguir «sin movimiento» de «sin datos» para que un sensor averiado no parezca una habitación tranquila.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RF-03. Registrar incidencias de los sensores
- **Descripción:** El sistema debe registrar las conexiones, desconexiones y calibraciones de cada sensor para explicar los huecos del histórico.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RF-04. Gestionar habitaciones
- **Descripción:** El sistema debe permitir que el administrador mantenga la lista de habitaciones para reflejar su casa.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RF-05. Gestionar sensores
- **Descripción:** El sistema debe permitir que el administrador mantenga la lista de sensores para saber cuáles forman parte del sistema.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RF-06. Asignar sensores a habitaciones
- **Descripción:** El sistema debe permitir que el administrador asigne un sensor a una habitación, sin alterar a qué habitación pertenecen los eventos anteriores.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RF-07. Avisar de sensores no registrados
- **Descripción:** El sistema debe mostrar al administrador los sensores que envían datos sin estar registrados, para que pueda darlos de alta.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RF-08. Simular sensores
- **Descripción:** El sistema debe permitir que el administrador simule sensores para probar el servidor sin hardware.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RF-09. Consultar el estado actual
- **Descripción:** El sistema debe permitir que el residente vea el estado actual de cada habitación cubierta para saber dónde hay movimiento.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 1.0.0
- **Estado:** Confirmado

### RF-10. Consultar el histórico
- **Descripción:** El sistema debe permitir que el residente consulte los eventos pasados por habitación y periodo para revisar la actividad.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 1.0.0
- **Estado:** Confirmado

### RF-11. Consultar la salud del sistema
- **Descripción:** El sistema debe permitir que el administrador vea qué módulos y sensores funcionan para localizar un fallo.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 1.0.0
- **Estado:** Confirmado

### RF-12. Limitar la conservación
- **Descripción:** El sistema debe eliminar los eventos que superen el periodo de conservación configurado, para no acumular datos sin límite.
- **Prioridad:** Baja
- **Origen:** Hoja de ruta, versión 1.0.0
- **Estado:** Confirmado

### RF-13. Grabar sesiones
- **Descripción:** El sistema debe permitir que el administrador grabe durante un periodo todas las lecturas, los datos CSI en bruto disponibles y los resultados de los algoritmos, para estudiarlos después.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.3.0
- **Estado:** Confirmado

### RF-14. Guardar la configuración de la sesión
- **Descripción:** El sistema debe guardar con cada sesión la configuración de los sensores y de los algoritmos en ese momento, para saber en qué condiciones se obtuvieron los datos.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 0.3.0
- **Estado:** Confirmado

### RF-15. Revisar una sesión
- **Descripción:** El sistema debe permitir que el administrador reproduzca una sesión grabada para estudiar con calma lo que ocurrió.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.3.0
- **Estado:** Confirmado

### RF-16. Eliminar una sesión
- **Descripción:** El sistema debe permitir que el administrador elimine una sesión para liberar espacio.
- **Prioridad:** Baja
- **Origen:** Hoja de ruta, versión 0.3.0
- **Estado:** Confirmado

### RF-17. Clasificar la intensidad
- **Descripción:** El sistema debe clasificar cada movimiento como leve, moderado o intenso para que el residente conozca el tipo de actividad.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 1.1.0
- **Estado:** Propuesto

### RF-18. Ver el mapa de la casa
- **Descripción:** El sistema debe permitir que el residente vea el estado de las habitaciones sobre un plano 2D para entenderlo de un vistazo.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 1.2.0
- **Estado:** Propuesto

### RF-19. Detectar caídas
- **Descripción:** El sistema debe detectar la caída de una persona que está sola en casa para poder pedir ayuda.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 1.3.0
- **Estado:** Propuesto

### RF-20. Alertar de una caída
- **Descripción:** El sistema debe avisar en el móvil del residente cuando se detecte una caída, para que se pueda reaccionar.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 1.3.0
- **Estado:** Propuesto

### RF-21. Estimar el número de personas
- **Descripción:** El sistema debe estimar cuántas personas hay en el conjunto de las habitaciones cubiertas para informar al residente.
- **Prioridad:** Baja
- **Origen:** Hoja de ruta, versión 1.4.0
- **Estado:** Propuesto

### RF-22. Iniciar sesión
- **Descripción:** El sistema debe exigir que el usuario se identifique antes de usar el panel, para que nadie más vea la actividad de la casa.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RF-23. Cerrar sesión
- **Descripción:** El sistema debe permitir que el usuario cierre su sesión para proteger el panel en un dispositivo compartido.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RF-24. Limitar las acciones por papel
- **Descripción:** El sistema debe reservar al administrador la configuración y la salud del sistema, para que un residente no pueda alterarlo.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RF-25. Gestionar cuentas
- **Descripción:** El sistema debe permitir que el administrador mantenga las cuentas del panel para decidir quién puede entrar.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RF-26. Ver las lecturas en vivo
- **Descripción:** El sistema debe permitir que el administrador vea en tiempo real los datos que se leen de cada sensor, para entender cómo reacciona la señal.
- **Prioridad:** Alta
- **Origen:** Usuario; hoja de ruta, versión 0.3.0
- **Estado:** Confirmado

### RF-27. Ver cómo trabaja un algoritmo
- **Descripción:** El sistema debe permitir que el administrador vea en tiempo real los pasos intermedios y la conclusión de cada algoritmo, para entender por qué decide lo que decide.
- **Prioridad:** Alta
- **Origen:** Usuario; hoja de ruta, versión 0.3.0
- **Estado:** Confirmado

### RF-28. Etiquetar sesiones
- **Descripción:** El sistema debe permitir que el administrador ponga etiquetas a una sesión para indicar en qué situación o con qué configuración se grabó.
- **Prioridad:** Alta
- **Origen:** Usuario; hoja de ruta, versión 0.3.0
- **Estado:** Confirmado

### RF-29. Comparar sesiones
- **Descripción:** El sistema debe permitir que el administrador compare dos sesiones para ver el efecto de un cambio de situación o de configuración.
- **Prioridad:** Media
- **Origen:** Usuario; hoja de ruta, versión 0.3.0
- **Estado:** Confirmado

### RF-30. Detectar movimiento con un algoritmo propio
- **Descripción:** El sistema debe calcular en el servidor, a partir del CSI en bruto, si hay movimiento, para poder observar y comparar cada paso del cálculo.
- **Prioridad:** Media
- **Origen:** Usuario; hoja de ruta, versión 0.3.0
- **Estado:** Confirmado

### RF-31. Organizar sesiones en carpetas
- **Descripción:** El sistema debe permitir que el administrador agrupe las sesiones en carpetas, con cada sesión en ninguna, una o varias a la vez, para encontrar juntas las que estudia juntas.
- **Prioridad:** Media
- **Origen:** Usuario
- **Estado:** Confirmado

## Requisitos no funcionales

### RNF-01. Latencia del panel
- **Descripción:** Rendimiento. Los cambios de estado se ven en el panel sin recargar la página.
- **Medida:** Menos de 3 s desde que el mensaje llega al broker hasta que se muestra.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 1.0.0
- **Estado:** Confirmado

### RNF-02. Aislamiento de fallos
- **Descripción:** Disponibilidad. El fallo de un módulo no detiene a los demás.
- **Medida:** Con el simulador activo, se para durante 10 min cada módulo distinto de `ingesta`, uno a uno: se registra el 100 % de los eventos.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RNF-03. Recuperación automática
- **Descripción:** Disponibilidad. Un módulo que termina de forma inesperada se reinicia solo.
- **Medida:** Vuelve a funcionar en menos de 30 s, sin intervención y sin duplicar eventos.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RNF-04. Degradación visible
- **Descripción:** Disponibilidad. Si falta una fuente de datos, el panel lo indica solo en la sección afectada.
- **Medida:** Al provocar un error en cada sección, retirar cada base de datos o parar el broker, las secciones que no dependen de ello siguen respondiendo y la afectada muestra «No disponible». Excepción: sin `acceso.db` no se puede entrar al panel.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 1.0.0
- **Estado:** Confirmado

### RNF-05. Aviso de sensor desconectado
- **Descripción:** Disponibilidad. El sistema detecta que un sensor ha dejado de comunicarse.
- **Medida:** Menos de 30 s desde que se corta la alimentación hasta que consta como desconectado.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RNF-06. Tolerancia a mensajes inválidos
- **Descripción:** Robustez. Un mensaje con formato o valor incorrecto se descarta y se anota en el registro.
- **Medida:** Tras 1000 mensajes inválidos mezclados con válidos, el módulo sigue activo y se procesa el 100 % de los válidos.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RNF-07. Tolerancia al bloqueo de la base
- **Descripción:** Robustez. Los eventos se conservan en memoria si la base no admite escrituras temporalmente.
- **Medida:** Ningún evento perdido con `eventos.db` bloqueada durante 60 s.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RNF-08. Tasa de detección
- **Descripción:** Calidad de la detección, medida con placas reales.
- **Medida:** Al menos 9 de cada 10 pasadas por la habitación.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 1.0.0
- **Estado:** Confirmado

### RNF-09. Falsos positivos
- **Descripción:** Calidad de la detección, medida con placas reales.
- **Medida:** Ninguno durante 1 h con la habitación vacía.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 1.0.0
- **Estado:** Confirmado

### RNF-10. Acierto de la intensidad
- **Descripción:** Calidad del algoritmo, medida con placas reales.
- **Medida:** Al menos 8 de cada 10 pruebas de cada nivel.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 1.1.0
- **Estado:** Propuesto

### RNF-11. Tasa de detección de caídas
- **Descripción:** Calidad del algoritmo, medida con placas reales.
- **Medida:** Al menos 9 de cada 10 caídas simuladas sobre colchón.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 1.3.0
- **Estado:** Propuesto

### RNF-12. Falsas alertas de caída
- **Descripción:** Calidad del algoritmo, medida con placas reales.
- **Medida:** Ninguna alerta en 10 repeticiones de cada acción: sentarse, agacharse y tumbarse en la cama.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 1.3.0
- **Estado:** Propuesto

### RNF-13. Latencia de la alerta
- **Descripción:** Rendimiento. La alerta llega pronto al móvil.
- **Medida:** Menos de 10 s desde la caída.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 1.3.0
- **Estado:** Propuesto

### RNF-14. Acierto del conteo
- **Descripción:** Calidad del algoritmo, medida con placas reales.
- **Medida:** Al menos 7 de cada 10 pruebas, con entre 0 y 3 personas.
- **Prioridad:** Baja
- **Origen:** Hoja de ruta, versión 1.4.0
- **Estado:** Propuesto

### RNF-15. Acceso al broker
- **Descripción:** Seguridad. El broker solo acepta clientes autenticados, y cada cliente accede solo a los temas que necesita.
- **Medida:** Se rechaza el 100 % de las conexiones anónimas y de las publicaciones en temas no autorizados.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RNF-16. Accesibilidad del estado
- **Descripción:** Accesibilidad. El estado no se comunica solo con el color.
- **Medida:** Cada estado incluye texto o icono, y el contraste del texto es de al menos 4,5:1.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 1.0.0
- **Estado:** Confirmado

### RNF-17. Pruebas sin hardware
- **Descripción:** Mantenibilidad. El servidor se puede probar sin placas.
- **Medida:** Los criterios de aceptación de CU-01 a CU-05, CU-07 a CU-09 y CU-13 a CU-15 se comprueban con el simulador, salvo los de calidad de la detección.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RNF-18. Pérdida en las sesiones
- **Descripción:** Integridad. Una sesión conserva casi todos los datos enviados.
- **Medida:** Menos del 1 % de lecturas y de lotes de CSI perdidos en una sesión de 10 min.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 0.3.0
- **Estado:** Confirmado

### RNF-19. Rapidez del histórico
- **Descripción:** Rendimiento. Consultar el histórico es ágil.
- **Medida:** Menos de 2 s para un periodo de 30 días, con un año de eventos guardados, en el servidor de RES-22.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 1.0.0
- **Estado:** Confirmado

### RNF-20. Panel cerrado sin sesión
- **Descripción:** Seguridad. Sin una sesión válida no se obtiene ningún dato del panel.
- **Medida:** El 100 % de las rutas, salvo el inicio de sesión y sus recursos visuales, rechaza una petición sin sesión. Si no se puede comprobar la sesión, también se rechaza.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RNF-21. Protección de contraseñas
- **Descripción:** Seguridad. Las contraseñas se guardan con una función de derivación lenta y una sal por cuenta.
- **Medida:** Ninguna contraseña ni identificador de sesión aparece en claro en la base de datos ni en los registros.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RNF-22. Límite de intentos
- **Descripción:** Seguridad. El sistema frena los intentos repetidos de adivinar una contraseña.
- **Medida:** Tras 5 fallos en 15 min para una misma cuenta y dirección de origen, se rechazan nuevos intentos durante 15 min.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RNF-23. Caducidad de la sesión
- **Descripción:** Seguridad. Una sesión olvidada no permanece abierta de forma indefinida.
- **Medida:** La sesión caduca a los 30 días de iniciarla, se haya usado o no.
- **Prioridad:** Media
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RNF-24. Acceso cifrado
- **Descripción:** Seguridad. Las credenciales y la sesión no viajan en claro, tampoco dentro de casa.
- **Medida:** El panel solo atiende por HTTPS; por HTTP no se sirve el formulario de acceso ni ningún dato.
- **Prioridad:** Alta
- **Origen:** Hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RNF-25. Contraseñas robustas
- **Descripción:** Seguridad. El sistema solo acepta contraseñas difíciles de adivinar.
- **Medida:** Se rechaza toda contraseña que no tenga al menos 10 caracteres, una minúscula, una mayúscula y un carácter especial (ni letra ni número), o que contenga espacios.
- **Prioridad:** Alta
- **Origen:** Usuario; hoja de ruta, versión 0.2.0
- **Estado:** Confirmado

### RNF-26. Latencia de la vista en vivo
- **Descripción:** Rendimiento. Lo que se ve en el laboratorio corresponde a lo que está pasando.
- **Medida:** Menos de 1 s desde que la lectura llega al broker hasta que se muestra, con las gráficas actualizadas al menos 4 veces por segundo.
- **Prioridad:** Alta
- **Origen:** Usuario; hoja de ruta, versión 0.3.0
- **Estado:** Confirmado

### RNF-27. Observar no altera
- **Descripción:** Aislamiento. Abrir el laboratorio o grabar una sesión no cambia lo que el sistema detecta.
- **Medida:** Un mismo escenario simulado produce los mismos eventos con el laboratorio y la grabación activos que sin ellos.
- **Prioridad:** Alta
- **Origen:** Usuario; hoja de ruta, versión 0.3.0
- **Estado:** Confirmado

### RNF-28. Adaptación al móvil
- **Descripción:** Usabilidad. El panel se puede usar igual desde el móvil y desde el ordenador.
- **Medida:** Con 360, 390 y 1280 px de ancho, todas las acciones de cada pantalla se pueden completar y la página no se desplaza en horizontal.
- **Prioridad:** Alta
- **Origen:** Usuario, especificación de la interfaz
- **Estado:** Confirmado
