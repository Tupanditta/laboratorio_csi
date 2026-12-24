"""Instala o actualiza el laboratorio en el servidor: sudo python3 -B -m despliegue.instalar

Se puede repetir: conserva los datos, los ajustes y las contraseñas. La versión nueva se
prepara aparte y solo sustituye a la que está en marcha si todas sus piezas cargan.
Usa solo la biblioteca estándar: se ejecuta antes de que exista el entorno virtual.
"""

import argparse
import ipaddress
import json
import os
import pwd
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from despliegue.broker.preparar_local import PERMISOS, cifrar, escribir_privado, usuarios, variable

CODE = Path(__file__).resolve().parents[1]
SYSTEMD = Path(__file__).with_name("systemd")
USUARIO = "laboratorio"
MODULOS = ("ingesta", "captura", "analisis", "panel")  # Los que son un servicio.
PAQUETES = ("contratos", *MODULOS, "simulador", "despliegue")
PUERTO_BROKER = 1883
VERSIONES_GUARDADAS = 2  # La actual y la anterior, para poder volver.
ORIGEN, IP_LAN = "LAB_PANEL_ORIGEN", "LAB_BROKER_IP_LAN"
AJUSTES_INICIALES = """\
# Ajustes del laboratorio. El instalador los conserva al actualizar.
# Después de cambiar algo a mano: sudo systemctl restart laboratorio.target

# Dirección con la que se abre el panel (nombre del servidor en Tailscale).
LAB_PANEL_ORIGEN=
# Dirección del servidor en la red local, para las placas. Se cambia con --ip-lan.
LAB_BROKER_IP_LAN=

# Opcionales
#LAB_CONSERVACION_DIAS=365
#LAB_MOVIMIENTO_UMBRAL=0.05
"""


class ErrorDeInstalacion(Exception):
    pass


@dataclass(frozen=True)
class Rutas:
    """Dónde va cada cosa. `raiz` solo cambia en las pruebas."""

    raiz: Path = Path("/")

    @property
    def programa(self) -> Path:
        return self.raiz / "opt/laboratorio-csi"

    @property
    def actual(self) -> Path:
        return self.programa / "actual"

    @property
    def config(self) -> Path:
        return self.raiz / "etc/laboratorio-csi"

    @property
    def datos(self) -> Path:
        return self.raiz / "var/lib/laboratorio-csi"

    @property
    def broker(self) -> Path:
        return self.raiz / "etc/mosquitto/laboratorio-csi"

    @property
    def broker_conf(self) -> Path:
        return self.raiz / "etc/mosquitto/conf.d/laboratorio-csi.conf"

    @property
    def apparmor(self) -> Path:
        return self.raiz / "etc/apparmor.d"

    @property
    def systemd(self) -> Path:
        return self.raiz / "etc/systemd/system"


def ejecutar(*orden: str | Path) -> None:
    try:
        subprocess.run([str(parte) for parte in orden], check=True)
    except (subprocess.CalledProcessError, OSError) as error:
        raise ErrorDeInstalacion(f"Ha fallado: {' '.join(map(str, orden))}") from error


# --- Ajustes ---


def comprobar_origen(texto: str) -> str:
    """Con puerto si el 443 es de otro programa. El navegador nunca escribe «:443»."""
    forma = r"https://[a-z0-9-]+(\.[a-z0-9-]+)*\.ts\.net(:(?!443$)[1-9][0-9]{0,4})?"
    if not re.fullmatch(forma, texto):
        raise ErrorDeInstalacion("La dirección del panel debe ser como https://nombre.red.ts.net")
    return texto


def comprobar_ip(texto: str) -> str:
    """Solo una dirección de la red local: así el broker no escucha en Tailscale (RES-21)."""
    try:
        ip = ipaddress.IPv4Address(texto)
    except ValueError:
        ip = None
    if ip is None or not ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_unspecified:
        raise ErrorDeInstalacion(f"«{texto}» no es una dirección de la red local")
    return texto


def comprobar_ip_propia(ip: str) -> None:
    with socket.socket() as prueba:
        try:
            prueba.bind((ip, 0))
        except OSError as error:
            raise ErrorDeInstalacion(f"Este servidor no tiene la dirección {ip}") from error


def origen_de_tailscale() -> str | None:
    try:
        salida = subprocess.run(
            ["tailscale", "status", "--json"], capture_output=True, text=True, check=True
        ).stdout
        nombre = json.loads(salida)["Self"]["DNSName"].rstrip(".")
        return comprobar_origen(f"https://{nombre}")
    except (OSError, subprocess.SubprocessError, ValueError, LookupError, TypeError):
        return None
    except ErrorDeInstalacion:  # Conectado a una red sin nombres `ts.net`.
        return None


def leer_variables(texto: str) -> dict[str, str]:
    pares = (linea.split("=", 1) for linea in texto.splitlines() if re.match(r"\w+=", linea))
    return {nombre: valor.strip() for nombre, valor in pares}


def cambiar_variable(texto: str, nombre: str, valor: str) -> str:
    """Cambia solo esa línea; el resto, comentarios incluidos, queda como estaba."""
    linea = f"{nombre}={valor}"
    nuevo, veces = re.subn(rf"(?m)^{nombre}=.*$", lambda _: linea, texto)
    return nuevo if veces else f"{texto.rstrip()}\n{linea}\n"


def _leer(ruta: Path) -> str | None:
    return ruta.read_text(encoding="utf-8") if ruta.exists() else None


def _guardar(ruta: Path, texto: str) -> None:
    """Sustituye el archivo de golpe: un corte de luz no lo deja a medias."""
    provisional = ruta.with_name(f"{ruta.name}.nuevo")
    escribir_privado(provisional, texto)
    provisional.replace(ruta)


def decidir_ajustes(rutas: Rutas, origen: str | None, ip_lan: str | None) -> str:
    """Contenido de `ajustes.env`: lo que ya había más lo que se pide ahora."""
    texto = _leer(rutas.config / "ajustes.env") or AJUSTES_INICIALES
    guardado = leer_variables(texto)
    origen = origen or guardado.get(ORIGEN) or origen_de_tailscale()
    if not origen:
        raise ErrorDeInstalacion(
            "No se ha podido leer el nombre del servidor en Tailscale. "
            "Indícalo con --origen https://nombre.red.ts.net"
        )
    texto = cambiar_variable(texto, ORIGEN, comprobar_origen(origen))
    if ip_lan is None:
        ip_lan = guardado.get(IP_LAN, "")
    if ip_lan == "ninguna":
        ip_lan = ""
    if ip_lan:
        comprobar_ip_propia(comprobar_ip(ip_lan))
    return cambiar_variable(texto, IP_LAN, ip_lan)


# --- Comprobaciones previas ---


def comprobar_servidor(rutas: Rutas) -> None:
    if sys.version_info < (3, 12):  # noqa: UP036 - se ejecuta con el Python del sistema
        raise ErrorDeInstalacion("Hace falta Python 3.12 o posterior (Ubuntu Server 24.04)")
    if shutil.which("mosquitto_passwd") is None:
        raise ErrorDeInstalacion("Falta Mosquitto: sudo apt install mosquitto")
    try:
        import ensurepip  # noqa: F401
    except ImportError as error:
        raise ErrorDeInstalacion("Falta venv: sudo apt install python3-venv") from error
    ajenas = [p for p in rutas.broker_conf.parent.glob("*.conf") if p != rutas.broker_conf]
    if ajenas:
        raise ErrorDeInstalacion(
            f"Mosquitto ya tiene otra configuración ({ajenas[0]}) y podrían contradecirse. "
            "Revísala y quítala de esa carpeta antes de seguir"
        )


def grabando(rutas: Rutas) -> bool:
    base = rutas.datos / "captura.db"
    if not base.exists():
        return False
    activo = subprocess.run(["systemctl", "is-active", "--quiet", "laboratorio@captura"])
    if activo.returncode != 0:
        return False
    with closing(sqlite3.connect(f"{base.as_uri()}?mode=ro", uri=True)) as db:
        return db.execute("SELECT 1 FROM sesion WHERE estado = 'en_curso'").fetchone() is not None


# --- Pasos ---


def preparar_version(rutas: Rutas, nombre: str) -> Path:
    """Copia el código e instala sus dependencias, sin tocar lo que está en marcha."""
    destino = rutas.programa / "versiones" / nombre
    destino.mkdir(parents=True)
    try:
        ignorar = shutil.ignore_patterns("pruebas", "__pycache__", ".*")
        for paquete in PAQUETES:
            shutil.copytree(CODE / paquete, destino / paquete, ignore=ignorar)
        shutil.copy(CODE / "requirements.txt", destino)
        python = destino / ".venv/bin/python"
        ejecutar(sys.executable, "-m", "venv", destino / ".venv")
        # Solo paquetes ya compilados: el servidor no tiene por qué tener compilador.
        ejecutar(
            *(python, "-m", "pip", "install", "--quiet", "--only-binary", ":all:"),
            *("--no-cache-dir", "--disable-pip-version-check", "--root-user-action", "ignore"),
            *("-r", destino / "requirements.txt"),
        )
        # Aquí falla si el procesador no admite alguna dependencia, como NumPy.
        for modulo in MODULOS:
            ejecutar(
                *("env", "-C", destino, python, "-B", "-c"),
                f"import {modulo}.__main__, numpy; numpy.fft.fft(numpy.ones(64))",
            )
        ejecutar(python, "-m", "compileall", "-q", *(destino / p for p in PAQUETES))
        # Los módulos leen el código, pero no lo pueden cambiar.
        ejecutar("chmod", "-R", "u+rwX,go+rX,go-w", destino)
    except BaseException:
        shutil.rmtree(destino, ignore_errors=True)
        raise
    return destino


def activar_version(rutas: Rutas, version: Path) -> None:
    anterior = rutas.actual.resolve() if rutas.actual.exists() else None
    enlace = rutas.programa / "actual.nuevo"
    enlace.unlink(missing_ok=True)
    enlace.symlink_to(version)
    enlace.replace(rutas.actual)
    conservar = {version.resolve(), anterior}
    otras = [v for v in (rutas.programa / "versiones").iterdir() if v.resolve() not in conservar]
    sobran = len(otras) + len(conservar - {None}) - VERSIONES_GUARDADAS
    for antigua in sorted(otras)[: max(0, sobran)]:
        shutil.rmtree(antigua)


def guardar_claves(rutas: Rutas, renovar: bool) -> dict[str, str]:
    """Contraseñas del broker. Las que ya existen se conservan: las placas llevan la suya."""
    maestro = rutas.config / "claves.env"
    guardadas = {} if renovar else leer_variables(_leer(maestro) or "")
    claves = {u: guardadas.get(variable(u)) or secrets.token_urlsafe(24) for u in usuarios()}
    cabecera = "# Contraseñas del broker. Las de las placas (c6-…) se ponen en su firmware.\n"
    _guardar(maestro, cabecera + "".join(f"{variable(u)}={c}\n" for u, c in claves.items()))
    for modulo in (*MODULOS, "simulador"):
        _guardar(rutas.config / f"{modulo}.env", f"{variable(modulo)}={claves[modulo]}\n")
    return claves


def configurar_broker(
    rutas: Rutas, claves: dict[str, str], ip_lan: str, puerto: int = PUERTO_BROKER
) -> None:
    rutas.broker.mkdir(parents=True, exist_ok=True, mode=0o700)
    archivo_claves, permisos = rutas.broker / "claves", rutas.broker / "permisos.acl"
    try:
        cifrar(archivo_claves, claves)
    except RuntimeError as error:
        raise ErrorDeInstalacion(str(error)) from error
    escribir_privado(permisos, PERMISOS.read_text(encoding="utf-8"))
    # Escucha en direcciones concretas y nunca en todas: ni Tailscale ni otra red llegan a él.
    escuchas = "".join(f"listener {puerto} {ip}\n" for ip in ("127.0.0.1", ip_lan) if ip)
    rutas.broker_conf.write_text(
        "# Lo escribe despliegue/instalar.py: los cambios a mano se pierden al actualizar.\n"
        f"{escuchas}"
        "allow_anonymous false\n"
        f"password_file {archivo_claves}\n"
        f"acl_file {permisos}\n",
        encoding="utf-8",
    )
    rutas.broker_conf.chmod(0o644)


def permitir_en_apparmor(rutas: Rutas) -> Path | None:
    """Deja que Mosquitto lea sus contraseñas y permisos. Devuelve el perfil que hay que recargar.

    Las versiones recientes de Ubuntu traen un perfil de AppArmor que limita qué puede leer.
    Se amplía en `local/`, el sitio previsto para ello, conservando lo que ya hubiera.
    """
    perfil = rutas.apparmor / "mosquitto"
    if not perfil.exists():
        return None
    regla = f"{rutas.broker}/* r,"
    propio = rutas.apparmor / "local/mosquitto"
    texto = _leer(propio) or ""
    if regla not in texto.splitlines():
        propio.parent.mkdir(exist_ok=True)
        separacion = "\n" if texto and not texto.endswith("\n") else ""
        propio.write_text(f"{texto}{separacion}{regla}\n", encoding="utf-8")
        propio.chmod(0o644)
    return perfil


def instalar_servicios(rutas: Rutas) -> None:
    """Copia los archivos de systemd."""
    rutas.systemd.mkdir(parents=True, exist_ok=True)
    for origen in SYSTEMD.rglob("*"):
        if not origen.is_file():
            continue
        relativa = origen.relative_to(SYSTEMD)
        if origen.name == "mosquitto.conf":
            relativa = Path("mosquitto.service.d/laboratorio-csi.conf")
        destino = rutas.systemd / relativa
        destino.parent.mkdir(exist_ok=True)
        shutil.copyfile(origen, destino)
        destino.chmod(0o644)


def crear_usuario() -> None:
    try:
        pwd.getpwnam(USUARIO)
    except KeyError:
        ejecutar(
            *("useradd", "--system", "--user-group", "--no-create-home"),
            *("--home-dir", "/nonexistent", "--shell", "/usr/sbin/nologin", USUARIO),
        )


def instalar(rutas: Rutas, origen: str | None, ip_lan: str | None, renovar: bool) -> None:
    comprobar_servidor(rutas)
    ajustes = decidir_ajustes(rutas, origen, ip_lan)
    print("Preparando la versión nueva. En el servidor puede tardar unos minutos…", flush=True)
    version = preparar_version(rutas, datetime.now().strftime("%Y%m%d-%H%M%S"))

    # Desde aquí se cambia lo que está en marcha.
    crear_usuario()
    rutas.config.mkdir(parents=True, exist_ok=True, mode=0o700)
    _guardar(rutas.config / "ajustes.env", ajustes)
    claves = guardar_claves(rutas, renovar)
    configurar_broker(rutas, claves, leer_variables(ajustes)[IP_LAN])
    ejecutar("chown", "-R", "mosquitto:mosquitto", rutas.broker)
    if perfil := permitir_en_apparmor(rutas):
        ejecutar("apparmor_parser", "-r", perfil)
    instalar_servicios(rutas)
    activar_version(rutas, version)

    ejecutar("systemctl", "daemon-reload")
    servicios = [f"laboratorio@{modulo}.service" for modulo in MODULOS]
    ejecutar("systemctl", "enable", "--quiet", "mosquitto", "laboratorio.target", *servicios)
    ejecutar("systemctl", "enable", "--quiet", "--now", "laboratorio-copias.timer")
    ejecutar("systemctl", "restart", "mosquitto")
    ejecutar("systemctl", "restart", *servicios)
    ejecutar("systemctl", "start", "laboratorio.target")
    # La primera copia, en cuanto hay algo que copiar. Si falla, lo dirá la comprobación.
    for _ in range(30):
        if (rutas.datos / "eventos.db").exists():
            break
        time.sleep(1)
    subprocess.run(["systemctl", "start", "laboratorio-copias.service"], capture_output=True)


def main(argumentos: list[str] | None = None) -> int:
    opciones = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    opciones.add_argument("--origen", help="dirección del panel; por defecto, la de Tailscale")
    opciones.add_argument(
        "--ip-lan",
        help="dirección del servidor en la red local, para las placas; «ninguna» deja de usarla",
    )
    opciones.add_argument(
        "--renovar-claves", action="store_true", help="cambia las contraseñas, también las placas"
    )
    opciones.add_argument(
        "--forzar", action="store_true", help="sigue aunque se esté grabando una sesión"
    )
    elegido = opciones.parse_args(argumentos)
    if os.geteuid() != 0:
        print("Error: ejecútalo con sudo", file=sys.stderr)
        return 1
    os.umask(0o022)
    rutas = Rutas()
    try:
        if not elegido.forzar and grabando(rutas):
            raise ErrorDeInstalacion(
                "Se está grabando una sesión y se interrumpiría. Detenla o usa --forzar"
            )
        instalar(rutas, elegido.origen, elegido.ip_lan, elegido.renovar_claves)
    except (ErrorDeInstalacion, OSError, sqlite3.Error) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print("Instalado. Comprobación:\n", flush=True)
    python = rutas.actual / ".venv/bin/python"
    return subprocess.run([python, "-m", "despliegue.comprobar"], cwd=rutas.actual).returncode


if __name__ == "__main__":
    sys.exit(main())
