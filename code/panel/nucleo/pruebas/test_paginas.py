"""Las páginas y sus recursos, sin navegador."""

import re

import pytest

from panel.nucleo.aplicacion import SECCIONES, crear
from panel.nucleo.paginas import PAGINAS, PANEL, RECURSOS_PUBLICOS
from panel.nucleo.pruebas.test_aplicacion import (  # noqa: F401
    config,
    entrar,
    navegador,
    plantilla,
    rota,
)

HTML = {"Accept": "text/html"}


def abrir(cliente, ruta):
    return cliente.get(ruta, headers=HTML, follow_redirects=False)


def menu(respuesta):
    return re.findall(r'<a href="/(\w+)"', respuesta.text.split("<main")[0])


def test_sin_sesion_se_va_a_la_entrada_y_se_vuelve(config):  # noqa: F811
    cliente = navegador(crear(config))
    for ruta, destino in (
        ("/", "%2F"),
        ("/historico?periodo=ayer&habitacion=2", "%2Fhistorico%3Fperiodo%3Dayer%26habitacion%3D2"),
        ("/inventada", "%2Finventada"),
    ):
        respuesta = abrir(cliente, ruta)
        assert respuesta.status_code == 303
        assert respuesta.headers["location"] == f"/entrar?ir={destino}"
    # La API y los recursos no son páginas, aunque los pida un navegador.
    for ruta in ("/api/estado", "/recursos/estado/pagina.js", "/recursos/comun/graficas.js"):
        assert abrir(cliente, ruta).status_code == 401


def test_la_entrada_y_lo_que_necesita_no_piden_sesion(config):  # noqa: F811
    cliente = navegador(crear(config))
    assert "Contraseña" in cliente.get("/entrar").text
    for ruta in RECURSOS_PUBLICOS:
        assert cliente.get(ruta).status_code == 200, ruta
    pagina = (PANEL / "acceso/vistas/entrar.html").read_text(encoding="utf-8")
    usados = set(re.findall(r'(?:src|href)="(/recursos/[^"#]+)', pagina))
    assert usados <= RECURSOS_PUBLICOS


def test_menu_y_permisos(config):  # noqa: F811
    assert PAGINAS.keys() == SECCIONES.keys()
    cliente = navegador(crear(config))
    entrar(cliente, "residente")
    estado = abrir(cliente, "/estado")
    assert estado.status_code == 200 and 'data-seccion="estado"' in estado.text
    assert set(menu(estado)) == {"estado", "historico"}
    for seccion in ("laboratorio", "sesiones", "configuracion", "salud"):
        rechazada = abrir(cliente, f"/{seccion}")
        assert rechazada.status_code == 403 and 'data-fallo="sin-permiso"' in rechazada.text
        assert cliente.get(f"/recursos/{seccion}/pagina.js").status_code == 403
    entrar(cliente, "admin")
    assert menu(abrir(cliente, "/salud")) == list(PAGINAS)
    assert cliente.get("/recursos/salud/pagina.js").status_code == 200
    assert abrir(cliente, "/inventada").status_code == 404


def test_una_seccion_rota_no_afecta_a_las_demas(config):  # noqa: F811
    cliente = navegador(crear(config, {**SECCIONES, "historico": rota}))
    entrar(cliente)
    caida = abrir(cliente, "/historico")
    assert caida.status_code == 503 and 'data-fallo="no-disponible"' in caida.text
    assert "historico" in menu(caida)
    assert abrir(cliente, "/estado").status_code == 200


def test_quitar_una_seccion_la_quita_del_menu(config):  # noqa: F811
    cliente = navegador(crear(config, {n: c for n, c in SECCIONES.items() if n != "salud"}))
    entrar(cliente)
    assert "salud" not in menu(abrir(cliente, "/estado"))
    assert abrir(cliente, "/salud").status_code == 404


@pytest.mark.parametrize("ruta", ["/estado", "/entrar", "/recursos/comun/dom.js", "/api/estado"])
def test_solo_se_admite_lo_que_sirve_el_panel(config, ruta):  # noqa: F811
    cliente = navegador(crear(config))
    entrar(cliente)
    politica = cliente.get(ruta).headers["content-security-policy"]
    assert "default-src 'none'" in politica and "script-src 'self'" in politica
    assert "unsafe" not in politica and "http" not in politica


def test_los_recursos_no_salen_de_su_carpeta(config):  # noqa: F811
    cliente = navegador(crear(config))
    entrar(cliente)
    for ruta in ("comun/../base.py", "comun/%2e%2e/base.py", "comun/..%2fbase.py", "nada/x.js"):
        assert cliente.get(f"/recursos/{ruta}").status_code == 404
    js = cliente.get("/recursos/comun/dom.js")
    assert js.headers["content-type"].startswith("text/javascript")
    assert js.headers["cache-control"] == "private, no-cache"
