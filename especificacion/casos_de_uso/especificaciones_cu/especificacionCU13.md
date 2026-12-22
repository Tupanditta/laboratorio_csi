# CU-13. Iniciar sesión

## Identificación
- **Actor principal:** ACT-01
- **Actores secundarios:** ACT-02
- **Objetivo:** Entrar al panel sin que lo pueda hacer nadie ajeno a la casa
- **Versión:** 0.2.0
- **Requisitos relacionados:** RF-22, RF-23, RF-24, RNF-17, RNF-20, RNF-21, RNF-22, RNF-23, RNF-24, RNF-28, RES-03, RES-14, RES-19, RES-21, RES-23, RES-24, RES-25, RES-26, RES-31

## Precondiciones
- El usuario tiene una cuenta activa (CU-14).
- El dispositivo del usuario está conectado a Tailscale.

## Disparador
El usuario abre el panel sin una sesión válida.

## Flujo principal
1. El usuario abre cualquier página del panel.
2. El sistema muestra el inicio de sesión.
3. El usuario escribe su nombre y su contraseña.
4. El sistema comprueba los datos, crea la sesión y muestra la página que se había pedido.

## Flujos alternativos y excepciones
### A1. Datos incorrectos o cuenta desactivada (desde el paso 4)
1. El sistema anota el intento y muestra «Usuario o contraseña incorrectos».
2. Vuelve al paso 3.

### A2. Demasiados intentos (desde el paso 4)
1. El sistema rechaza el intento sin comprobar la contraseña e indica que se pruebe más tarde.
2. Finaliza.

### A3. Página no permitida para su papel (desde el paso 4)
1. El sistema indica que no tiene permiso y ofrece ir al inicio.
2. Finaliza.

### A4. Cerrar sesión (desde el paso 4)
1. El usuario pide cerrar la sesión.
2. El sistema la elimina y muestra el inicio de sesión.
3. Finaliza.

### A5. La sesión caduca (desde el paso 4)
1. El sistema pide iniciar sesión de nuevo en la siguiente petición.
2. Vuelve al paso 3.

### A6. Los datos de acceso no están disponibles (desde los pasos 2 o 4)
1. El sistema no deja entrar y muestra «Acceso no disponible».
2. Finaliza.

## Reglas de presentación
- El mensaje de error no revela si la cuenta existe.
- El formulario se puede usar solo con el teclado y permite gestores de contraseñas.
- Las opciones reservadas al administrador no se muestran al residente.

## Postcondiciones
- Hay una sesión abierta a nombre del usuario, salvo en A4, donde deja de existir.

## Criterios de aceptación
- Desde un dispositivo sin Tailscale, aunque esté en la Wi‑Fi de casa, no se llega al panel.
- Una sesión de más de 30 días se rechaza; una de menos sigue siendo válida aunque lleve días sin usarse.
- Con datos correctos se llega a la página pedida.
- Sin sesión, ninguna página ni consulta de datos responde con información.
- Un nombre inexistente y una contraseña incorrecta dan el mismo mensaje.
- El sexto intento tras 5 fallos en 15 min se rechaza, aunque la contraseña sea correcta.
- Tras cerrar sesión, el identificador anterior deja de servir.
- Una petición de residente a una ruta de administrador se rechaza, aunque la escriba a mano.
- Con el panel parado, CU-01 sigue registrando eventos.
