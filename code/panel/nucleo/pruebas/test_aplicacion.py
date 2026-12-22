"""El panel completo, sin abrir un puerto."""

import sqlite3

import pytest
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from panel.acceso import COOKIE, crear_acceso
from panel.acceso.datos import Almacen
from panel.acceso.logica import Acceso
from panel.comun.seccion import Papel, Seccion
from panel.config import Config, ErrorDeConfiguracion, leer
from panel.nucleo.aplicacion import SECCIONES, crear

ORIGEN = "https://servidor.ejemplo.ts.net"
CLAVE = "Clave-Falsa"


def seccion(nombre, papel):
    rutas = APIRouter()

    @rutas.get("/dato")
    def dato():
        return {"seccion": nombre}

    @rutas.get("/error")
    def error():
        raise RuntimeError("detalle interno")

    @rutas.get("/a-medias")
    def a_medias():
        def partes():
            yield b"uno"
            raise RuntimeError("detalle interno")

        return StreamingResponse(partes())

    return lambda _config: Seccion(nombre, rutas, papel)


def rota(_config):
    raise RuntimeError("no carga")


PRUEBA = {
    "abierta": seccion("abierta", Papel.RESIDENTE),
    "rota": rota,
    "reservada": seccion("reservada", Papel.ADMINISTRADOR),
}


@pytest.fixture(scope="module")
def plantilla(tmp_path_factory):
    """Una base con dos cuentas. Se crea una vez: cifrar contraseñas es lento a propósito."""
    ruta = tmp_path_factory.mktemp("plantilla") / "acceso.db"
    acceso = Acceso(Almacen(ruta))
    acceso.crear_cuenta("admin", Papel.ADMINISTRADOR, CLAVE)
    acceso.crear_cuenta("residente", Papel.RESIDENTE, CLAVE)
    return ruta


@pytest.fixture
def config(plantilla, tmp_path):
    with sqlite3.connect(plantilla) as origen, sqlite3.connect(tmp_path / "acceso.db") as destino:
        origen.backup(destino)
    return Config(tmp_path, origen=ORIGEN)


def navegador(app):
    return TestClient(app, base_url=ORIGEN, headers={"Origin": ORIGEN}, client=("127.0.0.1", 1))


def entrar(cliente, nombre="admin", contrasena=CLAVE, **opciones):
    datos = {"nombre": nombre, "contrasena": contrasena}
    return cliente.post("/api/acceso/entrar", json=datos, **opciones)


def test_entrar_consultar_y_salir(config):
    cliente = navegador(crear(config, PRUEBA))
    respuesta = entrar(cliente)
    assert respuesta.json() == {"nombre": "admin", "papel": "administrador"}
    galleta = respuesta.headers["set-cookie"].lower()
    for atributo in ("secure", "httponly", "samesite=strict", "path=/", "max-age=2592000"):
        assert atributo in galleta
    assert "domain" not in galleta
    assert cliente.get("/api/acceso/yo").json()["nombre"] == "admin"
    assert cliente.get("/api/abierta/dato").json() == {"seccion": "abierta"}

    token = cliente.cookies[COOKIE]
    assert cliente.post("/api/acceso/salir").status_code == 204
    assert COOKIE not in cliente.cookies
    robado = cliente.get("/api/acceso/yo", headers={"Cookie": f"{COOKIE}={token}"})
    assert robado.status_code == 401


def test_sin_sesion_no_se_obtiene_nada(config):
    """Recorre todas las rutas que existen, incluidas las que se añadan en el futuro."""
    secciones = {**SECCIONES, **PRUEBA}
    cliente = navegador(crear(config, secciones))
    rutas = [
        (metodo, f"/api/{nombre}{ruta}")
        for nombre in ("abierta", "reservada", "rota", "inventada")
        for metodo, ruta in [("GET", "/dato"), ("GET", "/error"), ("POST", "/dato")]
    ]
    rutas += [("GET", "/"), ("GET", "/docs"), ("GET", "/openapi.json"), ("GET", "/redoc")]
    rutas += [("GET", "/api/acceso/yo"), ("POST", "/api/acceso/salir")]
    rutas += [("GET", "/api/acceso/entrar"), ("POST", "/api/acceso/entrar/")]
    cargadas = {n: cargar(config).rutas for n, cargar in secciones.items() if cargar is not rota}
    cargadas["acceso"] = crear_acceso(config.datos).rutas
    registradas = [
        (metodo, f"/api/{nombre}{ruta.path}")
        for nombre, rutas_seccion in cargadas.items()
        for ruta in rutas_seccion.routes
        for metodo in ruta.methods
    ]
    assert ("GET", "/api/reservada/dato") in registradas
    assert ("POST", "/api/configuracion/habitaciones") in registradas
    rutas += [ruta for ruta in registradas if ruta != ("POST", "/api/acceso/entrar")]
    for metodo, ruta in rutas:
        for cabeceras in ({}, {"Cookie": f"{COOKIE}=inventado"}):
            respuesta = cliente.request(metodo, ruta, headers=cabeceras, follow_redirects=False)
            assert respuesta.status_code == 401, (metodo, ruta)
            if metodo != "HEAD":
                assert respuesta.json() == {"detail": "Hay que iniciar sesión"}


def test_se_rechazan_websockets(config):
    cliente = navegador(crear(config, PRUEBA))
    with pytest.raises(WebSocketDisconnect), cliente.websocket_connect("/api/abierta/dato"):
        pass


def test_papeles(config):
    cliente = navegador(crear(config, PRUEBA))
    entrar(cliente, "residente")
    assert cliente.get("/api/abierta/dato").status_code == 200
    assert cliente.get("/api/reservada/dato").status_code == 403
    entrar(cliente, "admin")
    assert cliente.get("/api/reservada/dato").status_code == 200


def test_la_configuracion_es_solo_del_administrador(config):
    cliente = navegador(crear(config))
    nueva = {"nombre": "Salón"}
    entrar(cliente, "residente")
    assert cliente.get("/api/configuracion").status_code == 403
    assert cliente.post("/api/configuracion/habitaciones", json=nueva).status_code == 403
    entrar(cliente, "admin")
    assert cliente.get("/api/configuracion").json()["habitaciones"] == []
    assert cliente.post("/api/configuracion/habitaciones", json=nueva).status_code == 201


def test_sin_casa_db_se_puede_entrar_y_se_recupera(config):
    ruta = config.datos / "casa.db"
    ruta.mkdir()  # Impide abrirla.
    cliente = navegador(crear(config))
    assert entrar(cliente).status_code == 200
    respuesta = cliente.get("/api/configuracion")
    assert respuesta.status_code == 503
    assert respuesta.json() == {"detail": "No disponible", "seccion": "configuracion"}
    ruta.rmdir()
    assert cliente.get("/api/configuracion").status_code == 200


def test_un_error_no_afecta_a_las_demas_secciones(config):
    cliente = navegador(crear(config, PRUEBA))
    entrar(cliente)
    for ruta, nombre in [("/api/abierta/error", "abierta"), ("/api/rota/dato", "rota")]:
        respuesta = cliente.get(ruta)
        assert respuesta.status_code == 503
        assert respuesta.json() == {"detail": "No disponible", "seccion": nombre}
    assert cliente.get("/api/abierta/dato").status_code == 200
    assert cliente.get("/api/reservada/dato").status_code == 200


def test_un_error_a_medias_corta_la_respuesta(config):
    cliente = navegador(crear(config, PRUEBA))
    entrar(cliente)
    with pytest.raises(RuntimeError):
        cliente.get("/api/abierta/a-medias")


def test_mismo_mensaje_exista_o_no_la_cuenta(config):
    cliente = navegador(crear(config))
    mala, nadie = entrar(cliente, contrasena="mala"), entrar(cliente, "nadie")
    assert mala.status_code == nadie.status_code == 401
    assert mala.json() == nadie.json() == {"detail": "Usuario o contraseña incorrectos"}


def test_limite_de_intentos_por_dispositivo(config):
    cliente = navegador(crear(config))
    # La primera dirección la puede inventar el cliente; la última la añade Tailscale.
    codigos = [
        entrar(cliente, contrasena="mala", headers={"X-Forwarded-For": f"1.1.1.{n}, 100.64.0.1"})
        for n in range(6)
    ]
    assert [r.status_code for r in codigos] == [401] * 5 + [429]
    assert entrar(cliente, headers={"X-Forwarded-For": "100.64.0.2"}).status_code == 200


def test_no_se_aceptan_cambios_desde_otra_web(config):
    cliente = navegador(crear(config))
    for origen in ("https://otra.ejemplo", "null", "", ORIGEN + ".otra.ejemplo"):
        assert entrar(cliente, headers={"Origin": origen}).status_code == 403
    entrar(cliente)
    ajena = cliente.post("/api/acceso/salir", headers={"Origin": "https://otra.ejemplo"})
    assert ajena.status_code == 403
    assert cliente.get("/api/acceso/yo").status_code == 200


def test_la_respuesta_de_error_no_repite_la_contrasena(config):
    cliente = navegador(crear(config))
    respuesta = cliente.post("/api/acceso/entrar", json={"contrasena": CLAVE})
    assert (respuesta.status_code, CLAVE in respuesta.text) == (422, False)


def test_entrar_de_nuevo_cierra_la_sesion_anterior(config):
    cliente = navegador(crear(config))
    entrar(cliente)
    anterior = cliente.cookies[COOKIE]
    entrar(cliente)
    respuesta = cliente.get("/api/acceso/yo", headers={"Cookie": f"{COOKIE}={anterior}"})
    assert respuesta.status_code == 401


def test_sin_base_de_acceso_no_entra_nadie_y_se_recupera(config):
    ruta = config.datos / "acceso.db"
    aparte = ruta.with_name("aparte")
    ruta.rename(aparte)
    ruta.mkdir()  # Impide abrirla y volver a crearla.
    cliente = navegador(crear(config, PRUEBA))
    assert entrar(cliente).status_code == 503
    con_token = cliente.get("/api/abierta/dato", headers={"Cookie": f"{COOKIE}=x"})
    assert con_token.status_code == 503
    assert con_token.json() == {"detail": "Acceso no disponible"}
    ruta.rmdir()
    aparte.rename(ruta)
    assert entrar(cliente).status_code == 200


def test_cabeceras_de_seguridad(config):
    cliente = navegador(crear(config))
    for respuesta in (cliente.get("/"), entrar(cliente)):
        assert respuesta.headers["cache-control"] == "no-store"
        assert respuesta.headers["x-content-type-options"] == "nosniff"


def test_configuracion():
    config = leer({"LAB_DIR_DATOS": "/datos", "LAB_PANEL_PUERTO": "9000"})
    assert (config.puerto, config.origen) == (9000, "http://127.0.0.1:9000")
    assert leer({"LAB_DIR_DATOS": "/datos", "LAB_PANEL_ORIGEN": ORIGEN}).origen == ORIGEN


@pytest.mark.parametrize(
    "malo",
    [
        {"LAB_DIR_DATOS": ""},
        {"LAB_PANEL_PUERTO": "0"},
        {"LAB_PANEL_PUERTO": "x"},
        {"LAB_PANEL_ORIGEN": ORIGEN + "/"},
        {"LAB_PANEL_ORIGEN": "http://servidor.ejemplo.ts.net"},
        {"LAB_PANEL_ORIGEN": "servidor.ejemplo.ts.net"},
    ],
)
def test_configuracion_incorrecta(malo):
    with pytest.raises(ErrorDeConfiguracion):
        leer({"LAB_DIR_DATOS": "/datos", **malo})
