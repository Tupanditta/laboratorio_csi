import json
from datetime import date

import pytest

from despliegue import comprobar as c

ORIGEN = "https://servidor.ejemplo.ts.net"


def serve(destino="http://127.0.0.1:8000", funnel=False, sitio="servidor.ejemplo.ts.net:443"):
    return json.dumps(
        {
            "TCP": {"443": {"HTTPS": True}},
            "Web": {sitio: {"Handlers": {"/": {"Proxy": destino}}}},
            "AllowFunnel": {sitio: funnel},
        }
    )


@pytest.mark.parametrize(
    ("texto", "problema"),
    [
        (serve(), None),
        (serve(funnel=True), "--https=443 off"),
        (serve(destino="http://127.0.0.1:9000"), "lleva a otro programa"),
        (serve(sitio="otro.ejemplo.ts.net:443"), "falta publicar"),
        ("{}", "falta publicar"),
        ("null", "falta publicar"),
        ("", "falta publicar"),
        ("no es json", "no se entiende"),
    ],
)
def test_tailscale(texto, problema):
    resultado = c.revisar_tailscale(texto, ORIGEN)
    assert resultado is None if problema is None else problema in resultado


def test_tailscale_con_otro_programa_abierto_a_internet():
    otro, panel = "servidor.ejemplo.ts.net:443", "servidor.ejemplo.ts.net:8443"
    estado = {
        "Web": {
            otro: {"Handlers": {"/": {"Proxy": "http://127.0.0.1:8080"}}},
            panel: {"Handlers": {"/": {"Proxy": "http://127.0.0.1:8000"}}},
        },
        "AllowFunnel": {otro: True},
    }
    assert c.revisar_tailscale(json.dumps(estado), f"{ORIGEN}:8443") is None
    assert "otro programa" in c.revisar_tailscale(json.dumps(estado), ORIGEN)
    assert "--https=10000 8000" in c.revisar_tailscale(json.dumps(estado), f"{ORIGEN}:10000")
    estado["AllowFunnel"][panel] = True
    assert "--https=8443 off" in c.revisar_tailscale(json.dumps(estado), f"{ORIGEN}:8443")


@pytest.mark.parametrize(
    ("escuchan", "problema"),
    [
        (["127.0.0.1"], "no está abierto en 192.168.1.10"),
        (["127.0.0.1", "192.168.1.10"], None),
        (["127.0.0.1", "192.168.1.10", "0.0.0.0"], "también está abierto en 0.0.0.0"),
        ([], "nadie escucha"),
    ],
)
def test_donde_escucha_el_broker(monkeypatch, escuchan, problema):
    lineas = "\n".join(f"LISTEN 0 100 {ip}:1883 0.0.0.0:*" for ip in escuchan)
    monkeypatch.setattr(c, "_salida", lambda *_: lineas)
    resultado = c.escucha_solo(1883, ["127.0.0.1", "192.168.1.10"])
    assert resultado is None if problema is None else problema in resultado


def test_copia_reciente(tmp_path):
    hoy = date(2026, 5, 20)
    assert "no hay ninguna" in c.copia_reciente(tmp_path, hoy)
    (tmp_path / "2026-05-18").mkdir()
    (tmp_path / "2026-05-18/casa.db").touch()
    assert "no hay ninguna" in c.copia_reciente(tmp_path, hoy)
    (tmp_path / "2026-05-19").mkdir()
    (tmp_path / "2026-05-19/casa.db").touch()
    assert c.copia_reciente(tmp_path, hoy) is None


def test_carpeta_privada(tmp_path):
    tmp_path.chmod(0o700)
    assert c.carpeta_privada(tmp_path) is None
    tmp_path.chmod(0o755)
    assert "755" in c.carpeta_privada(tmp_path)
    assert c.carpeta_privada(tmp_path / "no") is not None
