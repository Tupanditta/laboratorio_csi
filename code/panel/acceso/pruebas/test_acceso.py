import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from argon2 import PasswordHasher

from panel.acceso import __main__ as ordenes
from panel.acceso import datos
from panel.acceso.datos import AccesoNoDisponible, Almacen, UltimoAdministrador
from panel.acceso.logica import (
    DIA_MS,
    MINUTO_MS,
    Acceso,
    CredencialesIncorrectas,
    DatoNoValido,
    DemasiadosIntentos,
    defectos,
)
from panel.comun.seccion import Papel

ESPECIFICACION = Path(__file__).resolve().parents[4] / "especificacion" / "base_datos.md"
CLAVE = "Clave-Falsa"
OTRA = "Otra-Clave-Falsa"
RAPIDO = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)


class Banco:
    def __init__(self, ruta):
        self.ruta = ruta
        self.ahora = 100 * DIA_MS
        self.almacen = Almacen(ruta, espera_ms=2000)
        self.acceso = Acceso(self.almacen, lambda: self.ahora, RAPIDO)

    def entrar(self, contrasena=CLAVE, nombre="ana", origen="100.64.0.1"):
        return self.acceso.entrar(nombre, contrasena, origen)

    def fallar(self, veces, **datos):
        for _ in range(veces):
            with pytest.raises(CredencialesIncorrectas):
                self.entrar("mala", **datos)

    def consultar(self, sql):
        db = sqlite3.connect(self.ruta)
        try:
            return db.execute(sql).fetchall()
        finally:
            db.close()


@pytest.fixture
def banco(tmp_path):
    banco = Banco(tmp_path / "datos" / "acceso.db")
    banco.acceso.crear_cuenta("ana", Papel.ADMINISTRADOR, CLAVE)
    return banco


# --- Contraseñas (RNF-25 y RNF-21) ---


@pytest.mark.parametrize(
    "valida", ["Abcdefgh-1", "abcdefghI_", "Ññññññññ¡¡", "A" + "a" * 254 + "!"]
)
def test_contrasena_valida(valida):
    assert defectos(valida) == []


@pytest.mark.parametrize(
    ("invalida", "falta"),
    [
        ("Abcdefg-1", "10 caracteres"),
        ("ABCDEFGH-1", "minúscula"),
        ("abcdefgh-1", "mayúscula"),
        ("Abcdefghi1", "especial"),
        ("Abcdefghiñ", "especial"),
        ("Abcdefgh\x001", "especial"),
        ("Abcd efgh-1", "espacios"),
        ("Abcdefgh-1\t", "espacios"),
        ("A-" + "a" * 255, "256"),
    ],
)
def test_contrasena_invalida(banco, invalida, falta):
    assert len(defectos(invalida)) == 1 and falta in defectos(invalida)[0]
    with pytest.raises(DatoNoValido):
        banco.acceso.crear_cuenta("otra", Papel.RESIDENTE, invalida)
    with pytest.raises(DatoNoValido):
        banco.acceso.cambiar_contrasena("ana", invalida)


def test_misma_contrasena_escrita_en_otro_dispositivo(banco):
    banco.acceso.crear_cuenta("luis", Papel.RESIDENTE, "Contrase\u00f1a-Falsa")
    assert banco.entrar("Contrasen\u0303a-Falsa", nombre="luis")


def test_nada_secreto_en_claro(banco):
    _, token = banco.entrar()
    for archivo in banco.ruta.parent.iterdir():
        contenido = archivo.read_bytes()
        assert CLAVE.encode() not in contenido
        assert token.encode() not in contenido
        assert archivo.stat().st_mode & 0o077 == 0, archivo
    assert PasswordHasher().hash("x").startswith("$argon2id$")


# --- Entrar y salir ---


def test_entrar_y_salir(banco):
    usuario, token = banco.entrar()
    assert banco.acceso.identificar(token) == usuario
    assert (usuario.nombre, usuario.papel) == ("ana", Papel.ADMINISTRADOR)
    banco.acceso.salir(token)
    assert banco.acceso.identificar(token) is None


def test_el_nombre_no_distingue_mayusculas(banco):
    assert banco.entrar(nombre="ANA")[0].nombre == "ana"


def test_cada_sesion_es_distinta(banco):
    (_, una), (_, otra) = banco.entrar(), banco.entrar()
    banco.acceso.salir(una)
    assert una != otra and banco.acceso.identificar(otra)


@pytest.mark.parametrize("token", ["", "x", "ñ", "' OR 1=1 --"])
def test_token_inventado(banco, token):
    banco.entrar()
    assert banco.acceso.identificar(token) is None


def test_la_sesion_dura_30_dias_aunque_no_se_use(banco):
    _, token = banco.entrar()
    banco.ahora += 30 * DIA_MS - 1
    assert banco.acceso.identificar(token)
    banco.ahora += 1
    assert banco.acceso.identificar(token) is None
    banco.entrar()  # Al entrar se limpian las caducadas.
    assert banco.consultar("SELECT count(*) FROM sesion") == [(1,)]


def test_cuenta_inexistente_hace_el_mismo_trabajo(banco, monkeypatch):
    comprobados = []
    original = PasswordHasher.verify
    monkeypatch.setattr(
        PasswordHasher, "verify", lambda s, h, c: comprobados.append(h) or original(s, h, c)
    )
    banco.fallar(1)
    banco.fallar(1, nombre="nadie")
    assert len(comprobados) == 2
    assert comprobados[0].rsplit("$", 2)[0] == comprobados[1].rsplit("$", 2)[0]


# --- Límite de intentos (RNF-22) ---


def test_bloqueo_tras_cinco_fallos_aunque_acierte(banco):
    banco.fallar(5)
    with pytest.raises(DemasiadosIntentos):
        banco.entrar()
    banco.ahora += 15 * MINUTO_MS - 1
    with pytest.raises(DemasiadosIntentos):
        banco.entrar()
    banco.ahora += 1
    assert banco.entrar()


def test_el_bloqueo_cuenta_desde_el_ultimo_fallo(banco):
    banco.fallar(4)
    banco.ahora += 14 * MINUTO_MS
    banco.fallar(1)
    banco.ahora += 14 * MINUTO_MS
    with pytest.raises(DemasiadosIntentos):
        banco.entrar()


def test_fallos_espaciados_no_bloquean(banco):
    for _ in range(12):
        banco.fallar(1)
        banco.ahora += 4 * MINUTO_MS


def test_el_bloqueo_es_por_cuenta_y_dispositivo(banco):
    banco.acceso.crear_cuenta("luis", Papel.RESIDENTE, CLAVE)
    banco.fallar(5)
    assert banco.entrar(origen="100.64.0.2")
    assert banco.entrar(nombre="luis")
    with pytest.raises(DemasiadosIntentos):
        banco.entrar(nombre="ANA")


def test_acertar_borra_los_fallos(banco):
    banco.fallar(4)
    banco.entrar()
    banco.fallar(4)
    assert banco.entrar()


def test_muchos_intentos_a_la_vez_no_saltan_el_limite(banco):
    def probar(_):
        try:
            banco.entrar("mala")
        except (CredencialesIncorrectas, DemasiadosIntentos) as error:
            return type(error)

    with ThreadPoolExecutor(20) as hilos:
        resultados = list(hilos.map(probar, range(40)))
    assert resultados.count(CredencialesIncorrectas) == 5
    assert resultados.count(DemasiadosIntentos) == 35


def test_los_intentos_se_borran_a_las_24_horas(banco):
    banco.fallar(3)
    banco.ahora += DIA_MS + 1
    banco.fallar(1)
    assert banco.consultar("SELECT count(*) FROM intento_fallido") == [(1,)]


# --- Cuentas (CU-14) ---


def test_instalacion_nueva_sin_cuentas(tmp_path):
    assert Banco(tmp_path / "acceso.db").acceso.cuentas() == []


def test_cambiar_contrasena_cierra_las_sesiones(banco):
    _, token = banco.entrar()
    banco.acceso.cambiar_contrasena("ana", OTRA)
    assert banco.acceso.identificar(token) is None
    banco.fallar(1, nombre="ana")
    assert banco.entrar(OTRA)


def test_desactivar_y_activar(banco):
    banco.acceso.crear_cuenta("luis", Papel.RESIDENTE, CLAVE)
    _, token = banco.entrar(nombre="luis")
    banco.acceso.desactivar("luis")
    assert banco.acceso.identificar(token) is None
    with pytest.raises(CredencialesIncorrectas):
        banco.entrar(nombre="luis")
    banco.acceso.activar("luis")
    assert banco.entrar(nombre="luis")


def test_no_se_puede_desactivar_al_ultimo_administrador(banco):
    banco.acceso.crear_cuenta("luis", Papel.RESIDENTE, CLAVE)
    with pytest.raises(UltimoAdministrador):
        banco.acceso.desactivar("ana")
    banco.acceso.crear_cuenta("eva", Papel.ADMINISTRADOR, CLAVE)
    banco.acceso.desactivar("ana")
    with pytest.raises(UltimoAdministrador):
        banco.acceso.desactivar("eva")


def test_contrasena_cambiada_mientras_se_comprobaba(banco):
    cuenta = banco.almacen.cuenta("ana")
    banco.acceso.cambiar_contrasena("ana", OTRA)
    assert banco.almacen.abrir_sesion(cuenta, "huella", banco.ahora, 0) is False


class Teclado:
    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)

    def __call__(self, _texto):
        if not self.respuestas:
            raise EOFError
        return self.respuestas.pop(0)


@pytest.fixture
def orden(tmp_path, monkeypatch):
    monkeypatch.setenv("LAB_DIR_DATOS", str(tmp_path))
    return lambda texto, *teclas: ordenes.main(texto.split(), Teclado(*teclas))


def test_ordenes(orden, capsys):
    teclas = ("corta", CLAVE, "distinta", CLAVE, CLAVE)
    assert orden("crear ana --papel administrador", *teclas) == 0
    assert orden("crear luis --papel residente", CLAVE, CLAVE) == 0
    assert orden("contrasena luis", OTRA, OTRA) == 0
    assert orden("desactivar luis") == 0
    assert orden("listar") == 0
    salida = capsys.readouterr().out
    assert "No es válida" in salida and "No coinciden" in salida
    assert re.search(r"^ana +administrador", salida, re.M)
    assert re.search(r"^luis +residente +desactivada", salida, re.M)
    assert CLAVE not in salida and OTRA not in salida


def test_ordenes_con_error(orden, capsys):
    orden("crear ana --papel administrador", CLAVE, CLAVE)
    for texto, mensaje in [
        ("crear ANA --papel residente", "Ya existe"),
        ("crear a/b --papel residente", "El nombre admite"),
        ("contrasena nadie", "No existe"),
        ("desactivar nadie", "No existe"),
        ("desactivar ana", "único administrador"),
        ("contrasena ana", "Cancelado"),
    ]:
        assert orden(texto) == 1
        assert mensaje in capsys.readouterr().err


# --- Base de datos ---


def test_el_esquema_es_el_de_la_especificacion(banco):
    seccion = ESPECIFICACION.read_text(encoding="utf-8").split("## 9. `acceso.db`")[1]
    modelo = sqlite3.connect(":memory:")
    modelo.executescript(re.search(r"```sql\n(.*?)```", seccion, re.S)[1])
    consulta = "SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY name"

    def normalizar(filas):
        return [(n, " ".join(re.sub(r"--.*", "", sql).split())) for n, sql in filas]

    assert normalizar(banco.consultar(consulta)) == normalizar(modelo.execute(consulta))


def test_migrar_hace_copia_y_si_falla_no_cambia_nada(banco, monkeypatch):
    rota = (*datos.MIGRACIONES, ("CREATE TABLE extra (x)", "ESTO NO ES SQL"))
    monkeypatch.setattr(datos, "MIGRACIONES", rota)
    with pytest.raises(AccesoNoDisponible):
        Almacen(banco.ruta).cuentas()
    assert banco.consultar("PRAGMA user_version") == [(1,)]
    copia = banco.ruta.with_name("acceso.db-copia-v1")
    assert copia.stat().st_mode & 0o077 == 0
    assert len(Almacen(banco.ruta)._abrir().execute("SELECT * FROM usuario").fetchall()) == 1


def test_dos_procesos_preparan_la_base_a_la_vez(tmp_path):
    ruta = tmp_path / "acceso.db"
    with ThreadPoolExecutor(8) as hilos:
        assert list(hilos.map(lambda _: Almacen(ruta).cuentas(), range(8))) == [[]] * 8
