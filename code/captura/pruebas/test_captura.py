"""Lógica, base de datos y configuración, sin broker."""

import re
import sqlite3
from pathlib import Path

import pytest

from captura import datos
from captura.config import ErrorDeConfiguracion, leer
from captura.datos import Almacen
from captura.entrada import Config, Csi, Lectura, MensajeInvalido, Traza, interpretar
from captura.logica import (
    Grabacion,
    Numerador,
    OrdenRechazada,
    Pendiente,
    comprobar_espacio,
    revisar_etiquetas,
)
from contratos import temas
from contratos.csi import Lote, Paquete, codificar
from contratos.mensajes import (
    ConfigAlgoritmo,
    Etiqueta,
    LecturaSensor,
    SensorSesion,
    TrazaAlgoritmo,
)

ESPECIFICACION = Path(__file__).resolve().parents[3] / "especificacion" / "base_datos.md"
VACIA = Etiqueta(nombre="vacía", tipo="situacion")
ANTENA = Etiqueta(nombre="antena externa", tipo="configuracion")


def sensor(sensor_id="c6-1", **cambios):
    base = {"habitacion": "Salón", "antena": "integrada", "modo": "router", "distancia_m": 3.5}
    return SensorSesion(sensor_id=sensor_id, **(base | cambios))


def lectura(secuencia, sensor_id="c6-1", instante=2000):
    valores = LecturaSensor(
        secuencia=secuencia, instante=instante, puntuacion=0.5, umbral=None, movimiento=True
    )
    return Lectura(sensor_id, valores)


def csi(secuencia, sensor_id="c6-1", datos=b"abc"):
    return Csi(sensor_id, secuencia, 25, 0, datos)


def config(umbral, version="1"):
    valores = ConfigAlgoritmo(version=version, parametros={"umbral": umbral}, pasos=())
    return Config("propio", "c6-1", valores)


def traza(version="1", sensor_id="c6-1"):
    pasos = [{"nombre": "resumen", "valor": 0.2}]
    valores = TrazaAlgoritmo(version=version, instante=2500, pasos=pasos, conclusion="movimiento")
    return Traza("propio", sensor_id, valores)


# --- Entrada ---

LOTE = codificar(Lote(5, 1, (Paquete(0, -50, b"ab"),)))


def test_interpreta_el_csi():
    recibido = interpretar("lab/sensores/c6-3/csi/bruto", LOTE)
    assert recibido == Csi("c6-3", 5, 1, 0, LOTE)


def test_configuracion_retirada():
    retirada = interpretar(temas.config_algoritmo("propio", "c6-1"), b"")
    assert retirada == Config("propio", "c6-1", None)


@pytest.mark.parametrize(
    ("tema", "valor"),
    [
        ("lab/sensores/c6-3/csi/bruto", LOTE[:-1]),
        ("lab/sensores/C6/csi/bruto", LOTE),
        ("lab/v1/sensor/c6-1/lectura", b"{}"),
        ("lab/v1/sensor/c6-1/estado", b"\xff"),
        ("lab/v1/algoritmo/A/traza/c6-1", b"{}"),
        ("lab/v1/captura/orden", b'{"accion":"otra"}'),
        ("lab/v1/captura/orden", b""),
        ("lab/v1/otro", b""),
    ],
)
def test_mensajes_invalidos(tema, valor):
    with pytest.raises(MensajeInvalido):
        interpretar(tema, valor)


# --- Lógica ---


def test_numeracion_cuenta_los_huecos_y_sigue_tras_un_reinicio():
    numerador = Numerador()
    assert [numerador.siguiente(n) for n in (7, 8, 11, 0, 1, 1)] == [0, 1, 4, 5, 6, 7]
    assert (numerador.recibidos, numerador.perdidos) == (6, 2)


def test_etiquetas():
    repetida = Etiqueta(nombre=" VACÍA ", tipo="situacion")
    assert revisar_etiquetas([VACIA, repetida, ANTENA]) == [VACIA, ANTENA]


@pytest.mark.parametrize(
    ("etiquetas", "motivo"),
    [
        ([], "situación"),
        ([ANTENA], "situación"),
        ([VACIA, Etiqueta(nombre="Vacía", tipo="configuracion")], "dos tipos"),
        ([Etiqueta(nombre=" ", tipo="situacion")], "blanco"),
    ],
)
def test_etiquetas_rechazadas(etiquetas, motivo):
    with pytest.raises(OrdenRechazada, match=motivo):
        revisar_etiquetas(etiquetas)


def test_espacio_minimo():
    comprobar_espacio(0.10)
    with pytest.raises(OrdenRechazada, match="10%"):
        comprobar_espacio(0.0999)


def test_solo_se_graban_los_sensores_elegidos():
    grabacion = Grabacion(1, "x", 1000, ["c6-1"], {("propio", "c6-2"): config(1).config})
    for entrada in (lectura(0, "c6-2"), csi(0, "c6-2"), traza(sensor_id="c6-2")):
        grabacion.recibir(entrada, 1500)
    assert not grabacion.pendiente


# --- Base de datos ---


@pytest.fixture
def almacen(tmp_path):
    almacen = Almacen(tmp_path / "datos" / "captura.db")
    yield almacen
    almacen.cerrar()


def consultar(almacen, sql):
    db = sqlite3.connect(almacen._ruta)
    try:
        return db.execute(sql).fetchall()
    finally:
        db.close()


def iniciar(almacen, nombre="Prueba", etiquetas=(VACIA,), sensores=None):
    return almacen.iniciar(nombre, None, etiquetas, sensores or [sensor()], 1000)


def grabar(almacen, sesion, entradas):
    grabacion = Grabacion(sesion, "Prueba", 1000, ["c6-1"], {("propio", "c6-1"): config(1).config})
    for entrada in entradas:
        grabacion.recibir(entrada, 3000)
    almacen.guardar(sesion, grabacion.pendiente)
    return grabacion


def test_guarda_datos_y_configuracion(almacen):
    sesion = iniciar(almacen)
    entradas = [lectura(4), lectura(6), csi(9), traza(), config(2), traza(), traza("2")]
    estado = grabar(almacen, sesion, entradas).estado()
    assert (estado.lecturas.recibidos, estado.lecturas.perdidos) == (2, 1)
    assert (estado.csi.recibidos, estado.resultados) == (1, 3)
    assert consultar(almacen, "SELECT * FROM lectura") == [
        (sesion, "c6-1", 0, 2000, 0.5, None, 1),
        (sesion, "c6-1", 2, 2000, 0.5, None, 1),
    ]
    assert consultar(almacen, "SELECT * FROM lote_csi") == [
        (sesion, "c6-1", 0, 3000, 25, 0, b"abc")
    ]
    # Cada resultado consta con los parámetros que había en ese momento.
    assert consultar(
        almacen,
        """SELECT a.version, a.parametros, r.pasos FROM resultado r
           JOIN sesion_algoritmo a ON a.id = r.algoritmo_id ORDER BY r.id""",
    ) == [
        ("1", '{"umbral":1}', '[{"nombre":"resumen","valor":0.2}]'),
        ("1", '{"umbral":2}', '[{"nombre":"resumen","valor":0.2}]'),
        ("2", "{}", '[{"nombre":"resumen","valor":0.2}]'),
    ]


def test_eliminar_borra_todo_lo_suyo_y_nada_mas(almacen):
    primera = iniciar(almacen, etiquetas=[VACIA, ANTENA])
    grabar(almacen, primera, [lectura(0), csi(0), traza()])
    almacen.terminar(primera, 5000, completa=True)
    segunda = iniciar(almacen)
    grabar(almacen, segunda, [lectura(0), csi(0), traza()])
    almacen.eliminar(primera)
    for tabla in ("sesion_sensor", "sesion_etiqueta", "sesion_algoritmo", "lectura", "lote_csi"):
        assert consultar(almacen, f"SELECT DISTINCT sesion_id FROM {tabla}") == [(segunda,)], tabla
    assert consultar(almacen, "SELECT count(*) FROM resultado") == [(1,)]
    assert consultar(almacen, "SELECT nombre FROM etiqueta") == [("vacía",)]
    with pytest.raises(OrdenRechazada, match="no existe"):
        almacen.eliminar(primera)


def test_eliminar_devuelve_el_espacio(almacen):
    sesion = iniciar(almacen)
    grabar(almacen, sesion, [csi(n, datos=bytes(3000)) for n in range(1000)])
    (antes,) = consultar(almacen, "PRAGMA page_count")[0]
    almacen.eliminar(sesion)
    almacen.devolver_espacio()
    (despues,) = consultar(almacen, "PRAGMA page_count")[0]
    assert despues < antes / 10


def test_corregir(almacen):
    sesion = iniciar(almacen, etiquetas=[VACIA, ANTENA])
    andando = Etiqueta(nombre="una persona andando", tipo="situacion")
    almacen.corregir(sesion, "Otro", "nota", [andando])
    assert consultar(almacen, "SELECT nombre, notas FROM sesion") == [("Otro", "nota")]
    assert consultar(almacen, "SELECT nombre FROM etiqueta") == [("una persona andando",)]


def test_una_etiqueta_no_cambia_de_tipo_y_si_falla_no_se_crea_nada(almacen):
    almacen.terminar(iniciar(almacen), 5000, completa=True)
    with pytest.raises(OrdenRechazada, match="otro tipo"):
        iniciar(almacen, etiquetas=[Etiqueta(nombre="VACÍA", tipo="configuracion")])
    assert consultar(almacen, "SELECT count(*) FROM sesion") == [(1,)]


def test_una_sesion_a_medias_se_cierra_en_su_ultimo_dato(almacen):
    assert almacen.interrumpir_abierta() is None
    grabar(almacen, iniciar(almacen), [lectura(0, instante=2000), csi(0)])
    assert almacen.interrumpir_abierta() == "Prueba"
    assert consultar(almacen, "SELECT estado, fin FROM sesion") == [("interrumpida", 3000)]
    iniciar(almacen, "Sin datos")
    almacen.interrumpir_abierta()
    assert consultar(almacen, "SELECT fin FROM sesion WHERE nombre = 'Sin datos'") == [(1000,)]


def test_si_falla_el_guardado_se_puede_repetir(almacen):
    sesion = iniciar(almacen)
    grabacion = Grabacion(sesion, "x", 1000, ["c6-1"], {})
    for n in range(3):
        grabacion.recibir(lectura(n), 0)
    bloqueo = sqlite3.connect(almacen._ruta, isolation_level=None)
    bloqueo.execute("BEGIN IMMEDIATE")
    with pytest.raises(sqlite3.OperationalError):
        almacen.guardar(sesion, grabacion.pendiente)
    bloqueo.execute("ROLLBACK")
    bloqueo.close()
    almacen.guardar(sesion, grabacion.pendiente)
    assert consultar(almacen, "SELECT count(*) FROM lectura") == [(3,)]


def test_el_esquema_es_el_de_la_especificacion(almacen):
    seccion = ESPECIFICACION.read_text(encoding="utf-8").split("## 6. `captura.db`")[1]
    modelo = sqlite3.connect(":memory:")
    modelo.executescript(re.search(r"```sql\n(.*?)```", seccion, re.S)[1])
    consulta = "SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY name"

    def normalizar(filas):
        return [(n, " ".join(re.sub(r"--.*", "", sql).split())) for n, sql in filas]

    assert normalizar(consultar(almacen, consulta)) == normalizar(modelo.execute(consulta))
    assert almacen._ruta.stat().st_mode & 0o077 == 0


def test_migrar_hace_copia_y_si_falla_no_cambia_nada(almacen, monkeypatch):
    iniciar(almacen)
    monkeypatch.setattr(datos, "MIGRACIONES", (*datos.MIGRACIONES, ("ESTO NO ES SQL",)))
    with pytest.raises(sqlite3.Error):
        Almacen(almacen._ruta)
    assert consultar(almacen, "PRAGMA user_version") == [(2,)]
    assert almacen._ruta.with_name("captura.db-copia-v2").exists()


def test_la_version_1_se_actualiza_sin_perder_sesiones(tmp_path, monkeypatch):
    todas = datos.MIGRACIONES
    monkeypatch.setattr(datos, "MIGRACIONES", todas[:1])
    ruta = tmp_path / "captura.db"
    antiguo = Almacen(ruta)
    antiguo._db.execute("INSERT INTO sesion VALUES (7, 'Antigua', NULL, 1, 2, 'completa')")
    antiguo.cerrar()
    monkeypatch.setattr(datos, "MIGRACIONES", todas)
    almacen = Almacen(ruta)
    almacen.organizar([7], [almacen.crear_carpeta("Salón")], [])
    assert consultar(almacen, "SELECT sesion_id FROM sesion_carpeta") == [(7,)]
    almacen.cerrar()


def test_una_sesion_puede_estar_en_varias_carpetas(almacen):
    salon, noche = almacen.crear_carpeta("Salón"), almacen.crear_carpeta("Noche")
    una = almacen.iniciar("Una", None, [VACIA], [sensor()], 1000, [salon])
    almacen.terminar(una, 5000, completa=True)
    dos = iniciar(almacen, "Dos")
    almacen.organizar([una, dos], [salon, noche], [])
    lugares = "SELECT carpeta_id, sesion_id FROM sesion_carpeta ORDER BY 1, 2"
    assert consultar(almacen, lugares) == [(salon, una), (salon, dos), (noche, una), (noche, dos)]
    almacen.organizar([una], [], [salon, 99])
    almacen.eliminar_carpeta(noche)  # Sus sesiones se conservan.
    assert consultar(almacen, lugares) == [(salon, dos)]
    assert consultar(almacen, "SELECT count(*) FROM sesion") == [(2,)]
    almacen.eliminar(dos)
    assert consultar(almacen, lugares) == []
    assert consultar(almacen, "SELECT nombre FROM carpeta") == [("Salón",)]


def test_carpetas_rechazadas(almacen):
    salon, sesion = almacen.crear_carpeta("Salón"), iniciar(almacen)
    otra = almacen.crear_carpeta("Otra")
    almacen.renombrar_carpeta(salon, "SALÓN")  # Cambiar solo las mayúsculas sí se puede.
    for accion in (
        lambda: almacen.crear_carpeta("salón"),
        lambda: almacen.renombrar_carpeta(otra, "salón"),
    ):
        with pytest.raises(OrdenRechazada, match="Ya existe la carpeta «SALÓN»"):
            accion()
    for accion in (
        lambda: almacen.renombrar_carpeta(99, "Nueva"),
        lambda: almacen.eliminar_carpeta(99),
        lambda: almacen.organizar([sesion], [salon, 99], []),
        lambda: almacen.organizar([sesion, 99], [salon], []),
    ):
        with pytest.raises(OrdenRechazada, match="no existe"):
            accion()
    assert consultar(almacen, "SELECT * FROM sesion_carpeta") == []  # Todo o nada.


def test_guardar_nada_no_falla(almacen):
    almacen.guardar(iniciar(almacen), Pendiente())


# --- Configuración ---

ENTORNO = {
    "LAB_MQTT_HOST": "127.0.0.1",
    "LAB_MQTT_PUERTO": "1884",
    "LAB_MQTT_CLAVE_CAPTURA": "clave-falsa-123",
    "LAB_DIR_DATOS": "/datos",
}


def test_configuracion():
    ajustes = leer(ENTORNO)
    assert ajustes.base == Path("/datos/captura.db")
    assert "clave-falsa-123" not in repr(ajustes)


@pytest.mark.parametrize("falta", ENTORNO)
def test_configuracion_incompleta(falta):
    with pytest.raises(ErrorDeConfiguracion, match=falta):
        leer({k: v for k, v in ENTORNO.items() if k != falta})


def test_puerto_invalido():
    with pytest.raises(ErrorDeConfiguracion, match="PUERTO"):
        leer({**ENTORNO, "LAB_MQTT_PUERTO": "0"})
