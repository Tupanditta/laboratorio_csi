# CU-14. Gestionar cuentas

## Identificación
- **Actor principal:** ACT-02
- **Actores secundarios:** ninguno
- **Objetivo:** Decidir quién puede entrar al panel
- **Versión:** 0.2.0
- **Requisitos relacionados:** RF-25, RNF-17, RNF-21, RNF-25, RES-14, RES-19, RES-23, RES-24, RES-25

## Precondiciones
- El administrador tiene acceso a la línea de órdenes del servidor.

## Disparador
El administrador ejecuta la orden de gestión de cuentas.

## Flujo principal
1. El administrador pide crear una cuenta e indica nombre y papel.
2. El sistema pide la contraseña dos veces, sin mostrarla.
3. El administrador escribe la contraseña.
4. El sistema crea la cuenta y lo confirma.

## Flujos alternativos y excepciones
### A1. Nombre repetido (desde el paso 1)
1. El sistema lo indica y no crea nada.
2. Finaliza.

### A2. Contraseña no válida (desde el paso 3)
1. El sistema indica si no coinciden o qué condiciones de RNF-25 incumple.
2. Vuelve al paso 2.

### A3. Cambiar la contraseña o desactivar la cuenta (desde el paso 1)
1. El administrador indica la cuenta y el cambio.
2. El sistema lo guarda y cierra todas las sesiones de esa cuenta.
3. Finaliza.

### A4. Último administrador (desde el paso 1)
1. El sistema rechaza desactivar la única cuenta de administrador activa.
2. Finaliza.

## Reglas de presentación
- Se usa desde la línea de órdenes; no tiene pantalla en el panel.
- La contraseña no se acepta como argumento de la orden, para que no quede en el historial.

## Postcondiciones
- La cuenta queda guardada en `acceso.db`.

## Criterios de aceptación
- Se rechaza una contraseña con 9 caracteres, sin minúscula, sin mayúscula, sin carácter especial o con un espacio; se acepta una de 10 que cumple todo. Se aplica al crear la cuenta y al cambiar la contraseña.
- Una cuenta nueva puede iniciar sesión en CU-13.
- Una cuenta desactivada no puede entrar y sus sesiones dejan de servir.
- No existe ninguna cuenta en una instalación nueva.
- La contraseña no aparece en la base de datos, los registros ni el historial de órdenes.
