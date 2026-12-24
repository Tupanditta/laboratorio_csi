# Instalar en el servidor

Para Ubuntu Server 24.04 o posterior. No hacen falta las placas: se pueden añadir después.

| Qué | Dónde |
|---|---|
| Programa (versión actual y anterior) | `/opt/laboratorio-csi` |
| Ajustes y contraseñas del broker | `/etc/laboratorio-csi` (solo `root`) |
| Bases de datos | `/var/lib/laboratorio-csi` |
| Copias diarias, las 7 últimas | `/var/lib/laboratorio-csi-copias` |

## 1. Preparar el servidor

```bash
sudo apt update && sudo apt install git python3-venv mosquitto
tailscale status        # Debe aparecer conectado
```

- En la consola de Tailscale, en **DNS**, activa **MagicDNS** y **HTTPS Certificates**.
- Si es un portátil, evita que se suspenda al cerrar la tapa. Crea `/etc/systemd/logind.conf.d/tapa.conf` con esto y reinicia:

  ```ini
  [Login]
  HandleLidSwitch=ignore
  HandleLidSwitchExternalPower=ignore
  ```

## 2. Instalar

Descarga el repositorio en tu carpeta personal y, desde `code/`:

```bash
sudo python3 -B -m despliegue.instalar
```

Al terminar revisa la instalación. La primera vez es normal que falte publicar el panel en Tailscale:

```bash
sudo tailscale serve --bg 8000
```

No uses `tailscale funnel`: abriría el panel a Internet.

## 3. Crear tu cuenta

```bash
sudo -u laboratorio env -C /opt/laboratorio-csi/actual LAB_DIR_DATOS=/var/lib/laboratorio-csi \
  .venv/bin/python -m panel.acceso crear admin --papel administrador
```

Abre el panel desde un dispositivo con Tailscale, en la dirección que muestra `tailscale serve status`.

## 4. Comprobar

Repítelo después de reiniciar el servidor (`sudo reboot`): todo debe arrancar solo.

```bash
cd /opt/laboratorio-csi/actual && sudo .venv/bin/python -m despliegue.comprobar
```

Falta una comprobación a mano, el límite de intentos. Escribe mal la contraseña 5 veces desde el móvil. El móvil debe quedar bloqueado 15 minutos, y desde otro dispositivo se debe poder entrar. Si también se bloquea el otro, el panel no está distinguiendo los dispositivos.

### Probar con sensores simulados

Hazlo antes de usarlo de verdad, porque los movimientos simulados quedan en el histórico. Registra `sim-1` y `sim-2` en **Configuración** y ejecuta:

```bash
sudo systemd-run --pty --uid=laboratorio --working-directory=/opt/laboratorio-csi/actual \
  -p EnvironmentFile=/etc/laboratorio-csi/simulador.env \
  -E LAB_MQTT_HOST=127.0.0.1 -E LAB_MQTT_PUERTO=1883 \
  /opt/laboratorio-csi/actual/.venv/bin/python -m simulador movimiento
```

Para vaciar después el histórico, **borrando todos los movimientos guardados**:

```bash
sudo systemctl stop laboratorio.target
sudo sh -c 'rm /var/lib/laboratorio-csi/eventos.db*'
sudo systemctl start laboratorio.target
```

## 5. Cuando lleguen las placas

Hasta entonces el broker solo escucha en el propio servidor. Reserva en el router una dirección fija para el servidor e indícala (la del ejemplo es inventada):

```bash
sudo python3 -B -m despliegue.instalar --ip-lan 192.168.1.10
sudo cat /etc/laboratorio-csi/claves.env     # Contraseñas de c6-1, c6-2…
```

Si `sudo ufw status` dice que el cortafuegos está activo, permite el paso solo desde tu red:

```bash
sudo ufw allow from 192.168.1.0/24 to any port 1883 proto tcp
```

No abras el puerto 1883 en el router.

## Compartir el servidor con otro programa

Cada programa necesita su propio puerto en Tailscale. Si el otro ya usa la dirección sin puerto, publica el panel en el 8443 e indícaselo al instalador (el nombre del ejemplo es inventado):

```bash
tailscale serve status                        # Comprueba antes que el 8443 está libre
sudo tailscale serve --bg --https=8443 8000
sudo python3 -B -m despliegue.instalar --origen https://servidor.ejemplo.ts.net:8443
```

- Abre siempre el panel con esa dirección, puerto incluido. Con otra responde «Origen no permitido».
- No publiques otro programa en el puerto del panel: le quitaría la dirección.
- `tailscale serve reset` y `tailscale funnel reset` borran la configuración de todos los programas.

## Actualizar

Detén antes cualquier grabación. En el repositorio descargado, desde `code/`:

```bash
git pull
sudo python3 -B -m despliegue.instalar
```

Conserva los datos, los ajustes y las contraseñas. Si la versión nueva no carga, sigue la que había. Para volver a la anterior:

```bash
ls /opt/laboratorio-csi/versiones
sudo ln -sfn /opt/laboratorio-csi/versiones/<la anterior> /opt/laboratorio-csi/actual
sudo systemctl restart laboratorio.target
```

Si la versión nueva cambió el formato de una base, la anterior no la abrirá. En ese caso, restaura también la copia de esa base. De `captura.db` no hay copia diaria, pero al cambiar de formato se guarda una al lado, `captura.db-copia-v<número>`.

## Restaurar una copia

Con `eventos.db`; para otra base, cambia el nombre. Lo que hubiera en ella después de la copia se pierde.

```bash
sudo systemctl stop laboratorio.target
cd /var/lib && sudo ls laboratorio-csi-copias
sudo rm -f laboratorio-csi/eventos.db-wal laboratorio-csi/eventos.db-shm
sudo install -o laboratorio -g laboratorio -m 600 \
  laboratorio-csi-copias/<día>/eventos.db laboratorio-csi/eventos.db
sudo systemctl start laboratorio.target
```

Las copias están en el mismo disco: si se rompe, se pierden. No incluyen `captura.db`, por su tamaño. Conviene llevarse de vez en cuando las dos carpetas a otro equipo.

## Órdenes útiles

```bash
systemctl status 'laboratorio@*'                  # Estado de los módulos
sudo journalctl -u laboratorio@ingesta -f         # Registro de un módulo
sudo systemctl restart laboratorio.target         # Reiniciar todos
sudo systemctl start laboratorio-copias           # Hacer una copia ahora
sudoedit /etc/laboratorio-csi/ajustes.env         # Cambiar ajustes; después, reiniciar
```
