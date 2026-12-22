"""Comprueba con un Mosquitto real el acceso y los permisos (RNF-15)."""

import pytest

pytestmark = pytest.mark.integracion


@pytest.mark.parametrize(("usuario", "clave"), [(None, None), ("ingesta", "mala"), ("nadie", "x")])
def test_rechaza_conexiones_sin_credenciales_validas(conectar, usuario, clave):
    assert conectar(usuario, clave).motivo.is_failure


@pytest.mark.parametrize(
    ("usuario", "tema", "permitido"),
    [
        ("c6-1", "lab/sensores/c6-1/status", True),
        ("c6-1", "lab/sensores/c6-2/status", False),
        ("c6-1", "lab/v1/sensor/c6-1/estado", False),
        ("simulador", "lab/sensores/sim-1/status", True),
        ("simulador", "lab/sensores/sim-lab/csi/bruto", True),
        ("simulador", "lab/sensores/c6-1/status", False),
        ("ingesta", "lab/v1/sensor/c6-1/estado", True),
        ("ingesta", "lab/v1/salud/ingesta", True),
        ("ingesta", "lab/v1/salud/panel", False),
        ("ingesta", "lab/sensores/c6-1/status", False),
        ("captura", "lab/v1/sensor/c6-3/csi", True),
        ("captura", "lab/v1/captura/estado", True),
        ("captura", "lab/v1/captura/orden", False),
        ("captura", "lab/v1/sensor/c6-3/lectura", False),
        ("analisis", "lab/v1/algoritmo/movimiento/traza/c6-3", True),
        ("analisis", "lab/v1/sensor/c6-3/evento", False),
        ("panel", "lab/v1/captura/orden", True),
        ("panel", "lab/v1/sensor/c6-1/estado", False),
    ],
)
def test_permisos_de_publicacion(conectar, usuario, tema, permitido):
    cliente = conectar(usuario)
    assert not cliente.motivo.is_failure
    assert cliente.puede_publicar(tema) is permitido


def test_permisos_de_lectura(conectar):
    """El panel recibe los mensajes internos, pero no los de las placas."""
    panel, ingesta, placa = conectar("panel"), conectar("ingesta"), conectar("c6-1")
    panel.suscribir("lab/#")
    ingesta.suscribir("lab/#")
    assert placa.puede_publicar("lab/sensores/c6-1/status")
    assert ingesta.esperar("lab/sensores/c6-1/status")
    # Este mensaje es posterior: si llega y el anterior no, es que se denegó.
    assert ingesta.puede_publicar("lab/v1/sensor/c6-1/estado")
    assert panel.esperar("lab/v1/sensor/c6-1/estado")
    assert "lab/sensores/c6-1/status" not in [tema for tema, *_ in panel.recibidos]
    assert "lab/v1/sensor/c6-1/estado" not in [tema for tema, *_ in ingesta.recibidos]


def test_archivos_privados_y_claves_cifradas(broker):
    carpeta, env, _, claves = broker
    for archivo in (env, carpeta / "claves", carpeta / "mosquitto.conf"):
        assert archivo.stat().st_mode & 0o077 == 0, archivo
    cifradas = (carpeta / "claves").read_text()
    assert claves and all(clave not in cifradas for clave in claves.values())
