"""Prepara un broker Mosquitto de desarrollo, accesible solo desde este ordenador.

Crea `code/.local/broker/` (configuración y contraseñas cifradas) y `code/.env`
(contraseñas aleatorias en claro, solo para desarrollo). Git ignora ambos.
"""

import argparse
import os
import secrets
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[2]
PERMISOS = Path(__file__).with_name("permisos.acl")
PUERTO = 1884  # Distinto del 1883, que puede estar usando el servicio del sistema.


def usuarios() -> list[str]:
    lineas = PERMISOS.read_text(encoding="utf-8").splitlines()
    return [linea.split()[1] for linea in lineas if linea.startswith("user ")]


def escribir_privado(ruta: Path, texto: str) -> None:
    ruta.unlink(missing_ok=True)
    descriptor = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
        archivo.write(texto)


def variable(usuario: str) -> str:
    return f"LAB_MQTT_CLAVE_{usuario.upper().replace('-', '_')}"


def cifrar(ruta: Path, claves: dict[str, str]) -> None:
    """Crea el archivo de contraseñas de Mosquitto."""
    cifrador = shutil.which("mosquitto_passwd")
    if cifrador is None:
        raise RuntimeError("Falta mosquitto_passwd: instala el paquete mosquitto")
    # Se cifran desde un archivo, no como argumento, para que no se vean en la lista de procesos.
    escribir_privado(ruta, "".join(f"{u}:{c}\n" for u, c in claves.items()))
    cifrado = subprocess.run([cifrador, "-U", str(ruta)], capture_output=True, text=True)
    if cifrado.returncode != 0:
        ruta.unlink()  # Contiene las contraseñas sin cifrar.
        raise RuntimeError(f"mosquitto_passwd ha fallado: {cifrado.stderr.strip()}")


def preparar(carpeta: Path, env: Path, puerto: int = PUERTO) -> dict[str, str]:
    """Genera los archivos y devuelve la contraseña de cada usuario."""
    carpeta.mkdir(parents=True, exist_ok=True, mode=0o700)
    claves = {usuario: secrets.token_urlsafe(24) for usuario in usuarios()}

    archivo_claves = carpeta / "claves"
    cifrar(archivo_claves, claves)
    escribir_privado(carpeta / "permisos.acl", PERMISOS.read_text(encoding="utf-8"))
    escribir_privado(
        carpeta / "mosquitto.conf",
        f"listener {puerto} 127.0.0.1\n"
        "allow_anonymous false\n"
        f"password_file {archivo_claves}\n"
        f"acl_file {carpeta / 'permisos.acl'}\n"
        "persistence true\n"
        f"persistence_location {carpeta}/\n",
    )
    variables = "".join(f"{variable(u)}={clave}\n" for u, clave in claves.items())
    datos = shlex.quote(str(carpeta.resolve().parent / "datos"))
    escribir_privado(
        env,
        f"LAB_MQTT_HOST=127.0.0.1\nLAB_MQTT_PUERTO={puerto}\nLAB_DIR_DATOS={datos}\n{variables}",
    )
    return claves


def main() -> int:
    opciones = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    opciones.add_argument("--renovar", action="store_true", help="sustituye las contraseñas")
    argumentos = opciones.parse_args()
    carpeta, env = CODE / ".local" / "broker", CODE / ".env"
    if not argumentos.renovar and (env.exists() or (carpeta / "claves").exists()):
        print("Ya está preparado. Usa --renovar para sustituir el .env y las contraseñas.")
        return 1
    preparar(carpeta, env)
    print(f"Listo. Arranca el broker con:\n  mosquitto -c '{carpeta / 'mosquitto.conf'}'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
