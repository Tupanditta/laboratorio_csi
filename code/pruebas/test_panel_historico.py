"""El histórico: de lo que guarda la ingesta a lo que ve el residente (CU-04)."""

import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ingesta.datos import Almacen as AlmacenIngesta
from ingesta.logica import (
    EstadoCambiado,
    EventoAbierto,
    EventoCerrado,
    Incidencia,
    IncidenciaRegistrada,
    Motivo,
)
from panel import configuracion
from panel.comun.seccion import Papel
from panel.config import Config
from panel.configuracion.datos import Antena, Uso
from panel.configuracion.logica import Casa
from panel.historico import Archivo, Historico, crear, crear_rutas, logica

DIA = logica.DIA_MS
AHORA = 100 * DIA


class Banco:
    def __init__(self, carpeta):
        self.carpeta, self.ahora = carpeta, AHORA
        self.reloj = 0  # Hora a la que se cambia la configuración
        almacen = configuracion.Almacen(carpeta / "casa.db")
        self.casa = Casa(almacen, None, lambda: self.reloj)
        self.ingesta = AlmacenIngesta(carpeta / "eventos.db")
        archivo = Archivo(carpeta / "casa.db", carpeta / "eventos.db")
        app = FastAPI()
        app.include_router(crear_rutas(Historico(archivo, lambda: self.ahora)))
        self.cliente = TestClient(app)
        self.salon = self.casa.crear_habitacion("Salón").id
        self.cocina = self.casa.crear_habitacion("Cocina").id
        for sensor in ("c6-1", "c6-2"):
            self.casa.registrar_sensor(sensor, sensor, Uso.DETECCION, Antena.INTEGRADA)
            self.estado(sensor)
        self.casa.asignar("c6-1", self.salon)
        self.casa.asignar("c6-2", self.cocina)

    def estado(self, sensor, conectado=True, calibrando=False, movimiento=False, instante=AHORA):
        self.ingesta.aplicar(
            [EstadoCambiado(sensor, conectado, calibrando, movimiento, None, instante)]
        )

    def movimiento(self, nombre, inicio, fin=None, sensor="c6-1", motivo=Motivo.NORMAL):
        cambios = [EventoAbierto(nombre, sensor, inicio, False)]
        if fin is not None:
            cambios.append(EventoCerrado(nombre, sensor, fin, motivo, None, None))
        self.ingesta.aplicar(cambios)

    def incidencias(self, *incidencias, sensor="c6-1"):
        self.ingesta.aplicar([IncidenciaRegistrada(sensor, Incidencia(t), i)
                              for t, i in incidencias])  # fmt: skip

    def pedir(self, ruta, **filtro):
        respuesta = self.cliente.get(ruta, params=filtro)
        assert respuesta.status_code == 200, respuesta.text
        return respuesta.json()

    def ids(self, **filtro):
        return "".join(e["id"] for e in self.pedir("/eventos", **filtro)["eventos"])

    def huecos(self, **filtro):
        return [(h["habitacion_id"], h["tipo"], h["inicio"], h["fin"])
                for h in self.pedir("/huecos", **filtro)["huecos"]]  # fmt: skip


@pytest.fixture
def banco(tmp_path):
    banco = Banco(tmp_path)
    yield banco
    banco.ingesta.cerrar()


# --- Movimientos ---


def test_por_defecto_las_ultimas_24_horas_y_lo_mas_reciente_primero(banco):
    banco.movimiento("a", AHORA - DIA - 500, AHORA - DIA - 400)
    banco.movimiento("b", AHORA - 900, AHORA - 800, motivo=Motivo.SIN_CONEXION)
    banco.movimiento("c", AHORA - 500, sensor="c6-2")
    banco.estado("c6-2", movimiento=True)
    datos = banco.pedir("/eventos")
    assert datos["eventos"] == [
        {"id": "c", "habitacion_id": banco.cocina, "sensor_id": "c6-2", "inicio": AHORA - 500,
         "estimado": False, "fin": None, "motivo_cierre": None, "en_curso": True},
        {"id": "b", "habitacion_id": banco.salon, "sensor_id": "c6-1", "inicio": AHORA - 900,
         "estimado": False, "fin": AHORA - 800, "motivo_cierre": "sin_conexion",
         "en_curso": False},
    ]  # fmt: skip
    assert datos["siguiente"] is None
    assert datos["hasta"] - datos["desde"] == DIA


def test_periodo(banco):
    for nombre, inicio, fin in (("a", 100, 200), ("b", 300, 400), ("c", 500, 600), ("d", 700, 800)):
        banco.movimiento(nombre, inicio, fin)
    banco.movimiento("e", 50, 900, sensor="c6-2")
    assert banco.ids(desde=350, hasta=700) == "cbe"  # También los que ya habían empezado.
    assert banco.ids(desde=400, hasta=500) == "e"  # El fin de uno no cuenta como parte de él.
    assert banco.ids(desde=350, hasta=700, habitacion=banco.salon) == "cb"
    assert banco.ids(desde=900, hasta=950) == ""


def test_un_movimiento_sigue_en_la_habitacion_donde_ocurrio(banco):
    banco.movimiento("a", 100, 200)
    banco.reloj = 300
    banco.casa.asignar("c6-1", banco.cocina, trasladar=True)
    banco.movimiento("b", 300, 400)
    banco.reloj = 500
    banco.casa.cambiar_sensor("c6-1", activo=False)
    banco.movimiento("c", 600, 700)
    banco.estado("c6-9")
    banco.movimiento("d", 650, 660, sensor="c6-9")  # Nunca se ha registrado.
    periodo = {"desde": 0, "hasta": 1000}
    assert banco.ids(**periodo) == "dcba"
    assert banco.ids(habitacion=banco.salon, **periodo) == "a"
    assert banco.ids(habitacion=banco.cocina, **periodo) == "b"
    assert banco.ids(sin_asignar=True, **periodo) == "dc"


def test_sin_ingesta_no_se_afirma_que_siga_en_curso(banco):
    banco.movimiento("a", AHORA - 60_000)
    banco.estado("c6-1", movimiento=True, instante=AHORA - 30_000)
    (evento,) = banco.pedir("/eventos")["eventos"]
    assert (evento["fin"], evento["en_curso"]) == (None, False)
    assert banco.huecos() == [(banco.salon, "sin_datos", AHORA - 30_000, None)]


def test_paginas(banco, monkeypatch):
    monkeypatch.setattr(Historico.movimientos, "__defaults__", (None, 2))
    for n, nombre in enumerate("abcde"):
        inicio = 100 * (n // 2)  # Varios empiezan a la vez.
        banco.movimiento(nombre, inicio, inicio + 90, sensor=f"c6-{n % 2 + 1}")
    banco.movimiento("f", 250, 900)
    vistos, cursor = "", {}
    while cursor is not None:
        datos = banco.pedir("/eventos", desde=80, hasta=300, **cursor)
        assert 0 < len(datos["eventos"]) <= 2
        vistos += "".join(e["id"] for e in datos["eventos"])
        cursor = datos["siguiente"] and {"cursor": datos["siguiente"]}
    assert vistos == "fedcba"
    # Un cursor de otra consulta no saca nada de fuera del periodo.
    assert banco.ids(desde=100, hasta=150, cursor="900:f") == "dc"


# --- Huecos ---


def test_huecos(banco):
    banco.incidencias(
        ("conectado", 100), ("desconectado", 200), ("conectado", 300),
        ("calibracion_inicio", 400), ("calibracion_fin", 450),
        ("calibracion_inicio", 500), ("desconectado", 550),
    )  # fmt: skip
    banco.estado("c6-1", conectado=False)
    todos = [
        (banco.salon, "sin_datos", 550, None),
        (banco.salon, "calibrando", 500, 550),
        (banco.salon, "calibrando", 400, 450),
        (banco.salon, "sin_datos", 200, 300),
    ]
    assert banco.huecos(desde=0, hasta=1000) == todos
    assert banco.huecos(desde=250, hasta=420) == todos[2:]  # Con su principio y fin reales.
    assert banco.huecos(desde=300, hasta=400) == []
    assert banco.huecos(desde=800, hasta=900) == todos[:1]
    assert banco.huecos(desde=0, hasta=1000, habitacion=banco.cocina) == []


def test_huecos_repartidos_entre_habitaciones(banco):
    banco.incidencias(("desconectado", 200), ("conectado", 600))
    banco.reloj = 300
    banco.casa.asignar("c6-1", banco.cocina, trasladar=True)
    banco.reloj = 400
    banco.casa.cambiar_sensor("c6-1", activo=False)  # Ya no cubre ninguna habitación.
    assert banco.huecos(desde=0, hasta=1000) == [
        (banco.cocina, "sin_datos", 300, 400),
        (banco.salon, "sin_datos", 200, 300),
    ]


def test_la_placa_de_laboratorio_no_deja_huecos(banco):
    banco.incidencias(("desconectado", 200))
    banco.casa.cambiar_sensor("c6-1", uso=Uso.LABORATORIO)
    assert banco.huecos(desde=0, hasta=1000) == []


def test_demasiados_huecos(banco, monkeypatch):
    monkeypatch.setattr(logica, "MAX_HUECOS", 1)
    banco.incidencias(
        ("desconectado", 1), ("conectado", 2), ("desconectado", 3), ("conectado", 4)
    )  # fmt: skip
    datos = banco.pedir("/huecos", desde=0, hasta=10)
    assert [h["inicio"] for h in datos["huecos"]] == [3]
    assert datos["recortados"] is True


# --- Peticiones ---


def test_habitaciones_tambien_las_desactivadas(banco):
    banco.casa.cambiar_habitacion(banco.cocina, activa=False)
    assert banco.pedir("/habitaciones") == [
        {"id": banco.cocina, "nombre": "Cocina", "activa": False},
        {"id": banco.salon, "nombre": "Salón", "activa": True},
    ]


@pytest.mark.parametrize("ruta", ["/eventos", "/huecos"])
@pytest.mark.parametrize("filtro", [{"desde": 5, "hasta": 5}, {"desde": 6, "hasta": 5}])
def test_periodo_no_valido(banco, ruta, filtro):
    respuesta = banco.cliente.get(ruta, params=filtro)
    assert respuesta.status_code == 422
    assert respuesta.json() == {"detail": "El inicio debe ser anterior al fin"}


@pytest.mark.parametrize(
    "filtro",
    [
        {"desde": -1}, {"hasta": 10**20}, {"habitacion": 0}, {"cursor": "1"},
        {"cursor": "1:' OR 1"}, {"habitacion": 1, "sin_asignar": True},
    ],
)  # fmt: skip
def test_peticiones_incorrectas(banco, filtro):
    assert banco.cliente.get("/eventos", params=filtro).status_code == 422


@pytest.mark.parametrize("base", ["casa.db", "eventos.db"])
def test_si_falta_una_base_no_esta_disponible(banco, base):
    for archivo in banco.carpeta.glob(f"{base}*"):
        archivo.unlink()
    respuesta = banco.cliente.get("/eventos")
    assert (respuesta.status_code, respuesta.json()) == (503, {"detail": "No disponible"})


def test_la_puede_usar_un_residente(tmp_path):
    seccion = crear(Config(tmp_path))
    assert (seccion.nombre, seccion.papel) == ("historico", Papel.RESIDENTE)


def test_un_mes_con_un_ano_guardado(banco):
    """RNF-19: menos de 2 s. Aquí se exige bastante menos, porque el servidor es más lento."""
    paso = 5 * 60_000
    banco.ingesta._db.execute("BEGIN")
    banco.ingesta._db.executemany(
        """INSERT INTO evento_movimiento (id, sensor_id, inicio, fin, motivo_cierre)
           VALUES (?, ?, ?, ?, 'normal')""",
        (
            (f"{n:08x}", f"c6-{n % 2 + 1}", n * paso // 2, n * paso // 2 + 60_000)
            for n in range(2 * 365 * DIA // paso)
        ),
    )
    banco.ingesta._db.execute("COMMIT")
    banco.ahora = 365 * DIA
    mes = {"desde": 335 * DIA, "hasta": 365 * DIA}
    for filtro in ({}, {"habitacion": banco.cocina}, {"sin_asignar": True}):
        inicio = time.perf_counter()
        banco.pedir("/eventos", **mes, **filtro)
        banco.pedir("/huecos", **mes)
        tardado = time.perf_counter() - inicio
        print(f"{filtro}: {tardado * 1000:.0f} ms")
        assert tardado < 0.5
