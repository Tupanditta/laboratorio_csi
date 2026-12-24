"""Revisa la instalación del servidor.

cd /opt/laboratorio-csi/actual && sudo .venv/bin/python -m despliegue.comprobar
"""

import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from datetime import date, timedelta
from pathlib import Path

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

CONFIG = Path("/etc/laboratorio-csi")
DATOS = Path("/var/lib/laboratorio-csi")
COPIAS = Path("/var/lib/laboratorio-csi-copias")
MODULOS = ("ingesta", "captura", "analisis", "panel")
PUERTO_BROKER, PUERTO_PANEL = 1883, 8000
ESPERA_S = 30  # Los módulos pueden estar arrancando, y el E6410 es lento.

Resultado = str | None  # El problema, o nada si está bien.


def _salida(*orden: str) -> str:
    try:
        return subprocess.run(orden, capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def servicio(nombre: str) -> Resultado:
    estado = _salida("systemctl", "is-active", nombre)
    if estado != "active":
        return f"está «{estado or 'desconocido'}». Mira: sudo journalctl -u {nombre} -n 30"
    if _salida("systemctl", "is-enabled", nombre) not in ("enabled", "static"):
        return "no arrancará al encender el servidor"
    return None


def _conectar(clave: str | None, al_recibir: Callable | None = None) -> bool:
    """Si el broker admite la conexión. Con `al_recibir`, lee la salud hasta que diga True."""
    cliente = mqtt.Client(CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)
    if clave:
        cliente.username_pw_set("panel", clave)
    respondido, terminado, admitido = threading.Event(), threading.Event(), []

    def al_conectar(_c, _u, _f, motivo, _p):
        admitido.append(not motivo.is_failure)
        if al_recibir and not motivo.is_failure:
            cliente.subscribe("lab/v1/salud/+", qos=1)
        respondido.set()

    cliente.on_connect = al_conectar
    if al_recibir:
        cliente.on_message = lambda _c, _u, m: al_recibir(m) and terminado.set()
    cliente.connect("127.0.0.1", PUERTO_BROKER)
    cliente.loop_start()
    try:
        if not respondido.wait(10):
            raise OSError("el broker no responde")
        if al_recibir and admitido[0]:
            terminado.wait(ESPERA_S)
    finally:
        cliente.disconnect()
        cliente.loop_stop()
    return admitido[0]


def broker_cerrado() -> Resultado:
    try:
        return "admite conexiones sin contraseña" if _conectar(None) else None
    except OSError as error:
        return f"no se puede conectar: {error}"


def modulos_funcionan(clave: str) -> Resultado:
    funcionan: set[str] = set()

    def al_recibir(mensaje) -> bool:
        modulo = mensaje.topic.rpartition("/")[2]
        try:
            bien = json.loads(mensaje.payload)["estado"] == "funciona"
        except (ValueError, KeyError, TypeError):
            bien = False
        (funcionan.add if bien else funcionan.discard)(modulo)
        return funcionan >= set(MODULOS)

    try:
        if not _conectar(clave, al_recibir):
            return "el broker no admite la contraseña guardada"
    except OSError as error:
        return f"no se puede conectar al broker: {error}"
    faltan = [m for m in MODULOS if m not in funcionan]
    return f"no dan señal: {', '.join(faltan)}" if faltan else None


def escucha_solo(puerto: int, permitidas: Iterable[str]) -> Resultado:
    lineas = _salida("ss", "-Hltn", f"sport = :{puerto}").splitlines()
    direcciones = {linea.split()[3].rpartition(":")[0] for linea in lineas}
    if not direcciones:
        return f"nadie escucha en el puerto {puerto}"
    if de_mas := direcciones - set(permitidas):
        return f"el puerto {puerto} también está abierto en {', '.join(sorted(de_mas))}"
    if faltan := set(permitidas) - direcciones:
        return f"el puerto {puerto} no está abierto en {', '.join(sorted(faltan))}"
    return None


def _codigo(ruta: str) -> int:
    try:
        direccion = f"http://127.0.0.1:{PUERTO_PANEL}{ruta}"
        with urllib.request.urlopen(direccion, timeout=10) as respuesta:
            return respuesta.status
    except urllib.error.HTTPError as error:
        return error.code


def panel_responde() -> Resultado:
    limite = time.monotonic() + ESPERA_S
    while True:
        try:
            if (codigo := _codigo("/entrar")) != 200:
                return f"la página de entrada responde {codigo}"
            codigo = _codigo("/api/estado")
            return None if codigo == 401 else f"sin iniciar sesión responde {codigo}, y no 401"
        except OSError as error:
            if time.monotonic() > limite:
                return f"no responde: {error}"
            time.sleep(1)


def _destinos(sitio: dict) -> dict[str, str]:
    manejadores = sitio.get("Handlers") or {}
    return {ruta: m.get("Proxy") or "otro contenido" for ruta, m in manejadores.items()}


def _es_el_panel(destino: str) -> bool:
    return destino.rstrip("/") in {f"http://{h}:{PUERTO_PANEL}" for h in ("127.0.0.1", "localhost")}


def revisar_tailscale(texto: str, origen: str) -> Resultado:
    """`texto` es la salida de `tailscale serve status --json`."""
    try:
        estado = json.loads(texto or "{}") or {}
    except ValueError:
        return "no se entiende la respuesta de tailscale"
    direccion = origen.removeprefix("https://")
    panel = direccion if ":" in direccion else f"{direccion}:443"
    puerto = panel.rpartition(":")[2]
    webs, publicas = estado.get("Web") or {}, estado.get("AllowFunnel") or {}
    # El servidor puede publicar otros programas, incluso en Internet: solo importa el panel.
    for sitio, contenido in webs.items():
        if publicas.get(sitio) and any(map(_es_el_panel, _destinos(contenido).values())):
            abierto = sitio.rpartition(":")[2]
            return f"está abierto a Internet: sudo tailscale funnel --https={abierto} off"
    destino = _destinos(webs.get(panel) or {}).get("/")
    if destino is None:
        return f"falta publicar el panel: sudo tailscale serve --bg --https={puerto} {PUERTO_PANEL}"
    if not _es_el_panel(destino):
        return (
            f"{origen} lleva a otro programa ({destino}). Mira «Compartir el servidor» en la guía"
        )
    return None


def carpeta_privada(carpeta: Path) -> Resultado:
    try:
        modo = carpeta.stat().st_mode & 0o777
    except OSError as error:
        return str(error)
    return f"tiene permisos {modo:o}, y no 700" if modo & 0o077 else None


def copia_reciente(copias: Path, hoy: date) -> Resultado:
    for dia in (hoy, hoy - timedelta(days=1)):
        carpeta = copias / dia.isoformat()
        if carpeta.is_dir() and any(carpeta.glob("*.db")):
            return None
    return "no hay ninguna de hoy ni de ayer. Hazla: sudo systemctl start laboratorio-copias"


def _variables(archivo: str) -> dict[str, str]:
    lineas = (CONFIG / archivo).read_text(encoding="utf-8").splitlines()
    return dict(linea.split("=", 1) for linea in lineas if "=" in linea and linea[0] != "#")


def revisiones() -> Iterable[tuple[str, Callable[[], Resultado]]]:
    ajustes = _variables("ajustes.env")
    clave = _variables("panel.env")["LAB_MQTT_CLAVE_PANEL"]
    red = [ip for ip in ("127.0.0.1", ajustes.get("LAB_BROKER_IP_LAN")) if ip]
    for nombre in ("mosquitto", *(f"laboratorio@{m}" for m in MODULOS), "laboratorio-copias.timer"):
        yield f"Servicio {nombre}", lambda n=nombre: servicio(n)
    yield "Los módulos se comunican", lambda: modulos_funcionan(clave)
    yield "El broker exige contraseña", broker_cerrado
    yield "El broker solo escucha donde debe", lambda: escucha_solo(PUERTO_BROKER, red)
    yield "El panel responde y exige iniciar sesión", panel_responde
    yield "El panel no está abierto a la red", lambda: escucha_solo(PUERTO_PANEL, ["127.0.0.1"])
    yield "Datos privados", lambda: carpeta_privada(DATOS)
    yield "Copia de seguridad", lambda: copia_reciente(COPIAS, date.today())
    yield (
        "Panel publicado en Tailscale con HTTPS",
        lambda: revisar_tailscale(
            _salida("tailscale", "serve", "status", "--json"), ajustes.get("LAB_PANEL_ORIGEN", "")
        ),
    )


def main() -> int:
    if os.geteuid() != 0:
        print("Error: ejecútalo con sudo", file=sys.stderr)
        return 1
    fallos = 0
    try:
        for nombre, revisar in revisiones():
            problema = revisar()
            fallos += problema is not None
            print(f"[{'FALLA' if problema else ' bien'}] {nombre}", flush=True)
            if problema:
                print(f"        {problema}")
    except (OSError, KeyError) as error:
        print(f"Error: la instalación está incompleta ({error})", file=sys.stderr)
        return 1
    print(f"\n{'Todo está bien.' if not fallos else f'Por resolver: {fallos}.'}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
