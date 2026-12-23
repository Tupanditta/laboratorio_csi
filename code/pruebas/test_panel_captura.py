"""El panel lee el `captura.db` que escribe `captura` (CU-09)."""

import json
import sqlite3

import pytest

from captura.datos import Almacen
from captura.logica import Algoritmo, FilaCsi, FilaLectura, FilaResultado, Pendiente
from contratos.csi import Lote, Paquete, codificar
from contratos.mensajes import Etiqueta, SensorSesion
from panel.sesiones import logica
from panel.sesiones.datos import Archivo, ArchivoNoDisponible
from panel.sesiones.logica import DatoNoValido, Sesiones
from panel.sesiones.ordenes import Grabadora

VACIA = Etiqueta(nombre="vacía", tipo="situacion")
ANTENA = Etiqueta(nombre="antena externa", tipo="configuracion")
PROPIO = Algoritmo("propio", "1", '{"umbral":0.5}')
LOTE = codificar(Lote(0, 1, (Paquete(0, -50, b"\x01\xff"),)))


@pytest.fixture
def banco(tmp_path):
    almacen = Almacen(tmp_path / "captura.db")
    yield almacen, Sesiones(Archivo(tmp_path / "captura.db"), Grabadora(), dict)
    almacen.cerrar()


def grabar(almacen, nombre="Prueba", etiquetas=(VACIA,), inicio=1000, datos=None):
    sensor = SensorSesion(sensor_id="c6-1", habitacion="Salón", antena="externa", modo="router")
    sesion = almacen.iniciar(nombre, None, etiquetas, [sensor], inicio)
    almacen.guardar(sesion, datos or Pendiente())
    almacen.terminar(sesion, inicio + 5000, completa=True)
    return sesion


def datos(cuantos=4, lote=LOTE):
    pasos = json.dumps([{"nombre": "variacion", "valor": [0.1, None]},
                        {"nombre": "resumen", "valor": 0.2}])  # fmt: skip
    return Pendiente(
        [PROPIO],
        [FilaLectura("c6-1", n * 2, 1000 + n * 100, 0.5, None, True) for n in range(cuantos)],
        [FilaCsi("c6-1", 0, 1100, 1, 0, lote)],
        [FilaResultado(PROPIO, "c6-1", 1050 + n * 100, "movimiento", pasos)
         for n in range(cuantos)],
    )  # fmt: skip


def test_lista_y_filtro_por_etiquetas(banco):
    almacen, sesiones = banco
    una = grabar(almacen, "Una", inicio=1000)
    dos = grabar(almacen, "Dos", [VACIA, ANTENA], inicio=2000)
    ids = {e["nombre"]: e["id"] for e in sesiones.etiquetas()}
    assert [e["sesiones"] for e in sesiones.etiquetas()] == [2, 1]

    def filtrar(*nombres):
        encontradas = sesiones._archivo.sesiones([ids[n] for n in nombres])
        return [s["id"] for s in encontradas]

    assert filtrar() == filtrar("vacía") == [dos, una]
    assert filtrar("antena externa") == filtrar("vacía", "antena externa") == [dos]
    etiquetas = sesiones._archivo.sesiones()[0]["etiquetas"]
    assert [e["nombre"] for e in etiquetas] == ["vacía", "antena externa"]


def test_carpetas(banco):
    almacen, sesiones = banco
    una, dos = grabar(almacen, "Una", inicio=1000), grabar(almacen, "Dos", [ANTENA], inicio=2000)
    salon, noche = almacen.crear_carpeta("Salón"), almacen.crear_carpeta("Noche")
    almacen.organizar([una], [salon, noche], [])
    en_noche, en_salon = {"id": noche, "nombre": "Noche"}, {"id": salon, "nombre": "Salón"}
    assert sesiones.carpetas() == {
        "carpetas": [en_noche | {"sesiones": 1}, en_salon | {"sesiones": 1}],
        "total": 2,
        "sin_carpeta": 1,
    }
    assert sesiones.ver(una)["carpetas"] == [en_noche, en_salon]
    assert [s["carpetas"] for s in sesiones._archivo.sesiones([])] == [[], [en_noche, en_salon]]
    assert [s["id"] for s in sesiones._archivo.sesiones([], salon)] == [una]
    assert [s["id"] for s in sesiones._archivo.sesiones([], sin_carpeta=True)] == [dos]
    antena = next(e["id"] for e in sesiones.etiquetas() if e["nombre"] == "antena externa")
    assert sesiones._archivo.sesiones([antena], salon) == []


def test_ver_configuracion_y_datos_perdidos(banco):
    almacen, sesiones = banco
    sesion = sesiones.ver(grabar(almacen, datos=datos()))
    (sensor,) = sesion["sensores"]
    assert (sensor["habitacion"], sensor["antena"]) == ("Salón", "externa")
    assert sensor["lecturas"] == {"recibidos": 4, "perdidos": 3}
    assert sensor["csi"] == {"recibidos": 1, "perdidos": 0}
    assert sesion["algoritmos"] == [
        {"nombre": "propio", "version": "1", "parametros": {"umbral": 0.5}, "resultados": 4}
    ]


def test_linea_de_tiempo_por_partes(banco, monkeypatch):
    almacen, sesiones = banco
    sesion = grabar(almacen, datos=datos(10))
    completa = sesiones.linea(sesion, "c6-1", 0, 10**15)
    assert (len(completa["lecturas"]), completa["siguiente"]) == (10, None)
    assert completa["resultados"][0]["pasos"] == [{"nombre": "resumen", "valor": 0.2}]
    assert completa["lecturas"][0]["movimiento"] is True

    monkeypatch.setattr(logica, "MAXIMO", 3)
    desde, lecturas, resultados = 0, [], []
    while desde is not None:
        parte = sesiones.linea(sesion, "c6-1", desde, 10**15)
        assert len(parte["lecturas"]) <= 3
        lecturas += parte["lecturas"]
        resultados += parte["resultados"]
        desde = parte["siguiente"]
    assert lecturas == completa["lecturas"] and resultados == completa["resultados"]
    with pytest.raises(DatoNoValido, match="no participó"):
        sesiones.linea(sesion, "c6-9", 0, 10)


def test_un_instante(banco):
    almacen, sesiones = banco
    sesion = grabar(almacen, datos=datos())
    momento = sesiones.instante(sesion, "c6-1", 1170)
    assert momento["lectura"]["instante"] == 1100
    assert momento["csi"] == {"secuencia": 0, "instante": 1100, "paquetes": 1, "rssi": -50,
                              "imaginaria": [1], "real": [-1]}  # fmt: skip
    (resultado,) = momento["resultados"]
    assert resultado["instante"] == 1150 and resultado["parametros"] == {"umbral": 0.5}
    assert resultado["pasos"][0]["valor"] == [0.1, None]
    antes = sesiones.instante(sesion, "c6-1", 10)
    assert antes == {"lectura": None, "resultados": [], "csi": None, "csi_ilegible": None}


def test_un_formato_desconocido_no_impide_ver_el_resto(banco):
    almacen, sesiones = banco
    sesion = grabar(almacen, datos=datos(lote=b"\x09" + LOTE[1:]))
    momento = sesiones.instante(sesion, "c6-1", 1170)
    assert momento["csi"] is None and "formato 9" in momento["csi_ilegible"]
    assert momento["lectura"] and momento["resultados"]


def test_archivo_que_falta_o_de_otra_version(tmp_path):
    archivo = Archivo(tmp_path / "captura.db")
    with pytest.raises(ArchivoNoDisponible):
        archivo.sesiones()
    assert not (tmp_path / "captura.db").exists()
    with sqlite3.connect(tmp_path / "captura.db") as db:
        db.execute("PRAGMA user_version = 99")
    with pytest.raises(ArchivoNoDisponible, match="99"):
        archivo.sesiones()
