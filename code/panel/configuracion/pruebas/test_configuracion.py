import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from panel.config import Config
from panel.configuracion import crear
from panel.configuracion.datos import Almacen, Antena, SensoresVistos, Uso
from panel.configuracion.logica import Casa, Conflicto, DatoNoValido, NoExiste, YaAsignado

ESPECIFICACION = Path(__file__).resolve().parents[4] / "especificacion" / "base_datos.md"


class Banco:
    def __init__(self, carpeta):
        self.ruta = carpeta / "casa.db"
        self.ahora = 1000
        self.casa = Casa(
            Almacen(self.ruta), SensoresVistos(carpeta / "eventos.db"), lambda: self.ahora
        )

    def sensor(self, identificador="c6-1", nombre="Mesa"):
        return self.casa.registrar_sensor(identificador, nombre, Uso.DETECCION, Antena.INTEGRADA)

    def consultar(self, sql):
        db = sqlite3.connect(self.ruta)
        try:
            return db.execute(sql).fetchall()
        finally:
            db.close()

    def asignaciones(self):
        return self.consultar(
            "SELECT sensor_id, habitacion_id, desde, hasta FROM asignacion ORDER BY id"
        )


@pytest.fixture
def banco(tmp_path):
    return Banco(tmp_path)


# --- Habitaciones (RF-04) ---


def test_crear_y_listar_habitaciones(banco):
    salon = banco.casa.crear_habitacion("  Salón   grande ")
    assert (salon.nombre, salon.activa) == ("Salón grande", True)
    assert banco.casa.resumen().habitaciones == [salon]


@pytest.mark.parametrize("repetido", ["Salón", " salón ", "SALÓN", "Salo\u0301n"])
def test_no_hay_dos_habitaciones_con_el_mismo_nombre(banco, repetido):
    banco.casa.crear_habitacion("Salón")
    cocina = banco.casa.crear_habitacion("Cocina")
    with pytest.raises(Conflicto, match="Salón"):
        banco.casa.crear_habitacion(repetido)
    with pytest.raises(Conflicto, match="Salón"):
        banco.casa.cambiar_habitacion(cocina.id, nombre=repetido)
    assert [h.nombre for h in banco.casa.resumen().habitaciones] == ["Cocina", "Salón"]


def test_el_aviso_indica_si_la_habitacion_repetida_esta_desactivada(banco):
    salon = banco.casa.crear_habitacion("Salón")
    banco.casa.cambiar_habitacion(salon.id, activa=False)
    with pytest.raises(Conflicto, match="desactivada"):
        banco.casa.crear_habitacion("Salón")


def test_una_habitacion_puede_cambiar_solo_las_mayusculas(banco):
    salon = banco.casa.crear_habitacion("salón")
    assert banco.casa.cambiar_habitacion(salon.id, nombre="Salón").nombre == "Salón"


@pytest.mark.parametrize("nombre", ["", "   ", "a" * 61, "a\x00b", "a\u202eb", "\ud800"])
def test_nombre_no_valido(banco, nombre):
    with pytest.raises(DatoNoValido):
        banco.casa.crear_habitacion(nombre)


# --- Sensores (RF-05) ---


def test_registrar_y_editar_un_sensor(banco):
    banco.sensor()
    cambiado = banco.casa.cambiar_sensor("c6-1", nombre="Puerta", antena=Antena.EXTERNA)
    assert banco.casa.resumen().sensores == [cambiado]
    assert (cambiado.nombre, cambiado.uso, cambiado.antena, cambiado.activo) == (
        "Puerta", Uso.DETECCION, Antena.EXTERNA, True,
    )  # fmt: skip


def test_identificador_repetido(banco):
    banco.sensor()
    with pytest.raises(Conflicto, match="c6-1"):
        banco.sensor(nombre="Otro")
    assert [s.nombre for s in banco.casa.resumen().sensores] == ["Mesa"]


@pytest.mark.parametrize("malo", ["", "C6-1", "c6/1", "#", "+", "-c6", "c6 1", "a" * 33, "c6\n"])
def test_identificador_no_valido(banco, malo):
    with pytest.raises(DatoNoValido):
        banco.sensor(malo)


# --- Asignaciones (RF-06) ---


@pytest.fixture
def dos(banco):
    """Dos habitaciones y un sensor asignado a la primera en el instante 1000."""
    salon, cocina = (banco.casa.crear_habitacion(n).id for n in ("Salón", "Cocina"))
    banco.sensor()
    assert banco.casa.asignar("c6-1", salon).habitacion_id == salon
    return salon, cocina


def test_trasladar_exige_confirmarlo_y_conserva_el_historico(banco, dos):
    salon, cocina = dos
    banco.ahora = 5000
    with pytest.raises(YaAsignado, match="Salón"):
        banco.casa.asignar("c6-1", cocina)
    assert banco.asignaciones() == [("c6-1", salon, 1000, None)]
    banco.casa.asignar("c6-1", cocina, trasladar=True)
    assert banco.asignaciones() == [("c6-1", salon, 1000, 5000), ("c6-1", cocina, 5000, None)]
    assert banco.casa.resumen().sensores[0].habitacion_id == cocina


def test_repetir_una_asignacion_no_cambia_nada(banco, dos):
    banco.ahora = 5000
    banco.casa.asignar("c6-1", dos[0])
    assert banco.asignaciones() == [("c6-1", dos[0], 1000, None)]


@pytest.mark.parametrize("ahora", [1000, 10])
def test_las_asignaciones_no_se_solapan_aunque_el_reloj_se_atrase(banco, dos, ahora):
    salon, cocina = dos
    banco.ahora = ahora
    banco.casa.asignar("c6-1", cocina, trasladar=True)
    banco.casa.cambiar_sensor("c6-1", activo=False)
    banco.casa.cambiar_sensor("c6-1", activo=True)
    banco.casa.asignar("c6-1", salon)
    tramos = banco.asignaciones()
    assert len(tramos) == 3
    for (_, _, desde, hasta), (_, _, siguiente, _) in zip(tramos, tramos[1:], strict=False):
        assert desde < hasta <= siguiente


@pytest.mark.parametrize("que", ["sensor", "habitacion"])
def test_desactivar_cierra_la_asignacion_y_no_se_recupera_sola(banco, dos, que):
    salon, _ = dos

    def activar(valor):
        if que == "sensor":
            banco.casa.cambiar_sensor("c6-1", activo=valor)
        else:
            banco.casa.cambiar_habitacion(salon, activa=valor)

    banco.ahora = 5000
    activar(False)
    assert banco.asignaciones() == [("c6-1", salon, 1000, 5000)]
    with pytest.raises(Conflicto, match="desactivad"):
        banco.casa.asignar("c6-1", salon)
    banco.ahora = 9000
    activar(False)  # Repetirlo no mueve el cierre.
    activar(True)
    assert banco.asignaciones() == [("c6-1", salon, 1000, 5000)]
    assert banco.casa.resumen().sensores[0].habitacion_id is None


def test_desactivar_una_habitacion_no_afecta_a_las_demas(banco, dos):
    salon, cocina = dos
    banco.sensor("c6-2")
    banco.casa.asignar("c6-2", cocina)
    banco.casa.cambiar_habitacion(salon, activa=False)
    assert {s.id: s.habitacion_id for s in banco.casa.resumen().sensores} == {
        "c6-1": None, "c6-2": cocina,
    }  # fmt: skip


def test_elementos_desconocidos(banco, dos):
    for accion in (
        lambda: banco.casa.asignar("c6-9", dos[0]),
        lambda: banco.casa.asignar("c6-1", 99),
        lambda: banco.casa.cambiar_sensor("c6-9", nombre="x"),
        lambda: banco.casa.cambiar_habitacion(99, nombre="x"),
    ):
        with pytest.raises(NoExiste):
            accion()


def test_traslados_a_la_vez_dejan_una_sola_asignacion(banco, dos):
    with ThreadPoolExecutor(8) as hilos:
        list(hilos.map(lambda n: banco.casa.asignar("c6-1", dos[n % 2], True), range(24)))
    tramos = banco.asignaciones()
    assert [hasta for *_, hasta in tramos].count(None) == 1
    assert all(a[3] == b[2] for a, b in zip(tramos, tramos[1:], strict=False))


# --- Base de datos ---


def test_el_esquema_es_el_de_la_especificacion(banco):
    banco.casa.resumen()
    seccion = ESPECIFICACION.read_text(encoding="utf-8").split("## 4. `casa.db`")[1]
    modelo = sqlite3.connect(":memory:")
    modelo.executescript(re.search(r"```sql\n(.*?)```", seccion, re.S)[1])
    consulta = "SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY name"

    def normalizar(filas):
        return [(n, " ".join(re.sub(r"--.*", "", sql).split())) for n, sql in filas]

    assert normalizar(banco.consultar(consulta)) == normalizar(modelo.execute(consulta))


# --- API ---


@pytest.fixture
def api(tmp_path):
    app = FastAPI()
    app.include_router(crear(Config(tmp_path)).rutas, prefix="/c")
    return TestClient(app)


def test_recorrido_por_la_api(api):
    assert api.get("/c").json() == {"habitaciones": [], "sensores": [], "no_registrados": None}
    salon = api.post("/c/habitaciones", json={"nombre": "Salón"})
    assert (salon.status_code, salon.json()) == (201, {"id": 1, "nombre": "Salón", "activa": True})
    cocina = api.post("/c/habitaciones", json={"nombre": "Cocina"}).json()
    datos = {"id": "c6-1", "nombre": "Mesa", "uso": "deteccion", "antena": "externa"}
    sensor = api.post("/c/sensores", json=datos)
    assert sensor.status_code == 201
    assert sensor.json() == datos | {"activo": True, "habitacion_id": None}

    ruta = "/c/sensores/c6-1/asignacion"
    assert api.put(ruta, json={"habitacion_id": 1}).json()["habitacion_id"] == 1
    aviso = api.put(ruta, json={"habitacion_id": cocina["id"]})
    assert aviso.status_code == 409
    assert aviso.json() == {"detail": "El sensor ya está en «Salón»", "confirmar": "trasladar"}
    traslado = api.put(ruta, json={"habitacion_id": cocina["id"], "trasladar": True})
    assert traslado.json()["habitacion_id"] == cocina["id"]

    assert api.patch("/c/sensores/c6-1", json={"activo": False}).json()["habitacion_id"] is None
    assert api.patch("/c/habitaciones/1", json={"activa": False}).json()["activa"] is False
    repetida = api.post("/c/habitaciones", json={"nombre": "Cocina"})
    assert (repetida.status_code, "confirmar" in repetida.json()) == (409, False)


@pytest.mark.parametrize(
    ("metodo", "ruta", "datos", "codigo"),
    [
        ("POST", "/habitaciones", {"nombre": " "}, 422),
        ("POST", "/habitaciones", {"nombre": "x", "otro": 1}, 422),
        ("PATCH", "/habitaciones/1", {"activa": "no"}, 422),
        ("PATCH", "/habitaciones/1", {"nombre": "x"}, 404),
        ("PATCH", f"/habitaciones/{2**70}", {"nombre": "x"}, 422),
        ("POST", "/sensores", {"id": "C6", "nombre": "x", "uso": "deteccion",
                               "antena": "externa"}, 422),
        ("POST", "/sensores", {"id": "c6", "nombre": "x", "uso": "otro",
                               "antena": "externa"}, 422),
        ("PUT", "/sensores/c6-9/asignacion", {"habitacion_id": 1}, 404),
        ("PUT", "/sensores/c6-9/asignacion", {"habitacion_id": 2**70}, 422),
        ("DELETE", "/sensores/c6-1", None, 405),
        ("DELETE", "/habitaciones/1", None, 405),
    ],
)  # fmt: skip
def test_peticiones_incorrectas(api, metodo, ruta, datos, codigo):
    assert api.request(metodo, f"/c{ruta}", json=datos).status_code == codigo
