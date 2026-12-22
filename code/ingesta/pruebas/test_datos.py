import re
import sqlite3
import time
from pathlib import Path

import pytest

from ingesta import datos
from ingesta.datos import Almacen, ErrorDeEsquema
from ingesta.escritor import DIA_MS, Escritor, compactar
from ingesta.logica import (
    EstadoCambiado,
    EventoAbierto,
    EventoActualizado,
    EventoCerrado,
    Incidencia,
    IncidenciaRegistrada,
    Lectura,
    Motivo,
    SensorGuardado,
    UmbralCambiado,
)

ESPECIFICACION = Path(__file__).resolve().parents[3] / "especificacion" / "base_datos.md"


@pytest.fixture
def ruta(tmp_path):
    return tmp_path / "nueva" / "eventos.db"


@pytest.fixture
def almacen(ruta):
    almacen = Almacen(ruta, espera_ms=50)
    yield almacen
    almacen.cerrar()


def consultar(ruta, sql):
    db = sqlite3.connect(ruta)
    try:
        return db.execute(sql).fetchall()
    finally:
        db.close()


def abierto(numero, sensor="s", inicio=100):
    return EventoAbierto(f"e{numero}", sensor, inicio, False)


def cerrado(numero, sensor="s", fin=200):
    return EventoCerrado(f"e{numero}", sensor, fin, Motivo.NORMAL, 0.5, 0.6)


def test_el_esquema_es_el_de_la_especificacion(almacen, ruta):
    seccion = ESPECIFICACION.read_text(encoding="utf-8").split("## 5. `eventos.db`")[1]
    modelo = sqlite3.connect(":memory:")
    modelo.executescript(re.search(r"```sql\n(.*?)```", seccion, re.S)[1])
    consulta = "SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY name"

    def normalizar(filas):
        return [(n, " ".join(re.sub(r"--.*", "", sql).split())) for n, sql in filas]

    assert normalizar(consultar(ruta, consulta)) == normalizar(modelo.execute(consulta))


def test_guardar_y_cargar(almacen):
    almacen.aplicar(
        [
            EstadoCambiado("s", True, False, True, 0.7, 150),
            abierto(1),
            EventoActualizado("e1", 0.5, 0.7),
            EstadoCambiado("t", False, None, None, None, 160),
            IncidenciaRegistrada("t", Incidencia.DESCONECTADO, 160),
        ]
    )
    assert almacen.cargar() == [
        SensorGuardado("s", True, False, 150, "e1", 100, 0.5, 0.7, True),
        SensorGuardado("t", False, None, 160, conexion_registrada=False),
    ]


def test_carga_la_ultima_conexion_registrada(almacen):
    """Un sensor puede constar conectado y llevar un rato sin enviar lecturas."""
    almacen.aplicar(
        [
            EstadoCambiado("s", True, False, None, None, 300),
            IncidenciaRegistrada("s", Incidencia.CONECTADO, 100),
            IncidenciaRegistrada("s", Incidencia.DESCONECTADO, 200),
            IncidenciaRegistrada("s", Incidencia.CALIBRACION_FIN, 250),
        ]
    )
    (guardado,) = almacen.cargar()
    assert (guardado.conectado, guardado.conexion_registrada) == (True, False)


def test_carga_un_evento_en_curso_aunque_falte_el_estado(almacen):
    almacen.aplicar([abierto(1)])
    assert almacen.cargar() == [SensorGuardado("s", False, None, 100, "e1", 100)]


def test_un_evento_cerrado_no_cambia(almacen, ruta):
    almacen.aplicar([abierto(1), cerrado(1), abierto(1), cerrado(1, fin=999)])
    almacen.aplicar([EventoActualizado("e1", 0.9, 0.9)])
    consulta = "SELECT id, fin, puntuacion_media FROM evento_movimiento"
    assert consultar(ruta, consulta) == [("e1", 200, 0.5)]


def test_se_guarda_todo_o_nada(almacen, ruta):
    with pytest.raises(sqlite3.IntegrityError):
        almacen.aplicar([abierto(1), abierto(2)])
    assert consultar(ruta, "SELECT * FROM evento_movimiento") == []


def test_reabrir_conserva_los_datos(almacen, ruta):
    almacen.aplicar([abierto(1)])
    segundo = Almacen(ruta)
    assert len(segundo.cargar()) == 1
    segundo.cerrar()


def test_rechaza_una_base_mas_moderna(almacen, ruta):
    db = sqlite3.connect(ruta)
    db.execute("PRAGMA user_version = 99")
    db.close()
    with pytest.raises(ErrorDeEsquema, match="99"):
        Almacen(ruta)


def test_migrar_hace_copia_y_si_falla_no_cambia_nada(almacen, ruta, monkeypatch):
    almacen.aplicar([abierto(1)])
    almacen.cerrar()
    rota = (*datos.MIGRACIONES, ("CREATE TABLE extra (x)", "ESTO NO ES SQL"))
    monkeypatch.setattr(datos, "MIGRACIONES", rota)
    with pytest.raises(sqlite3.OperationalError):
        Almacen(ruta)
    assert consultar(ruta, "PRAGMA user_version") == [(1,)]
    assert not consultar(ruta, "SELECT 1 FROM sqlite_master WHERE name = 'extra'")
    copia = ruta.with_name("eventos.db-copia-v1")
    assert consultar(copia, "SELECT id FROM evento_movimiento") == [("e1",)]


def test_borrar_caducados_respeta_lo_reciente_y_lo_que_sigue_en_curso(almacen, ruta):
    almacen.aplicar([abierto(1), cerrado(1, fin=200), abierto(2), cerrado(2, fin=500)])
    almacen.aplicar([abierto(3)])
    almacen.aplicar([IncidenciaRegistrada("s", Incidencia.CONECTADO, i) for i in (100, 600)])
    assert almacen.borrar_anteriores(500, maximo=1) == 2
    assert almacen.borrar_anteriores(500, maximo=1) == 0
    assert consultar(ruta, "SELECT id FROM evento_movimiento ORDER BY id") == [("e2",), ("e3",)]
    assert consultar(ruta, "SELECT instante FROM evento_sensor") == [(600,)]


# --- Escritor ---


def test_compactar_conserva_eventos_e_incidencias():
    incidencia = IncidenciaRegistrada("s", Incidencia.CONECTADO, 1)
    estados = [EstadoCambiado("s", True, False, True, i / 10, i) for i in range(5)]
    otro = EstadoCambiado("t", True, False, True, 0.1, 1)
    medias = [EventoActualizado("e1", i / 10, 0.9) for i in range(5)]
    mezcla = [incidencia, abierto(1), otro]
    for estado, media in zip(estados, medias, strict=True):
        mezcla += [estado, media]
    mezcla += [cerrado(1), incidencia]
    assert compactar(mezcla) == [
        incidencia, abierto(1), otro, estados[-1], medias[-1], cerrado(1), incidencia,
    ]  # fmt: skip


def test_base_bloqueada_no_pierde_eventos(almacen, ruta, caplog):
    escritor = Escritor(almacen, 365, lambda: 1000)
    bloqueo = sqlite3.connect(ruta, isolation_level=None)
    bloqueo.execute("BEGIN IMMEDIATE")
    escritor.start()
    for n in range(50):
        escritor.guardar([abierto(n), EventoActualizado(f"e{n}", 0.5, 0.5), cerrado(n)])
    time.sleep(1)
    assert consultar(ruta, "SELECT count(*) FROM evento_movimiento") == [(0,)]
    bloqueo.execute("ROLLBACK")
    bloqueo.close()
    assert escritor.terminar(10)
    consulta = "SELECT count(*), count(fin) FROM evento_movimiento"
    assert consultar(ruta, consulta) == [(50, 50)]
    assert sum("se reintenta" in r.message for r in caplog.records) == 1


def test_un_cambio_incoherente_no_bloquea_al_resto(almacen, ruta, caplog):
    escritor = Escritor(almacen, 365, lambda: 1000)
    escritor.guardar([abierto(1), abierto(2), cerrado(1), abierto(3)])
    escritor.start()
    assert escritor.terminar(10)
    consulta = "SELECT id FROM evento_movimiento ORDER BY id"
    assert consultar(ruta, consulta) == [("e1",), ("e3",)]
    assert sum("Cambio descartado" in r.message for r in caplog.records) == 1


def test_limpia_al_arrancar_y_no_guarda_lecturas(almacen, ruta):
    almacen.aplicar([abierto(1), cerrado(1)])
    escritor = Escritor(almacen, 1, lambda: DIA_MS + 201)
    escritor.start()
    escritor.guardar([Lectura("s", 0, 1, 0.1, None, None), UmbralCambiado("s", 0.5)])
    limite = time.monotonic() + 5
    while consultar(ruta, "SELECT * FROM evento_movimiento") and time.monotonic() < limite:
        time.sleep(0.02)
    assert consultar(ruta, "SELECT * FROM evento_movimiento") == []
    assert escritor.terminar(5)
