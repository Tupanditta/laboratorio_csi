"""El panel lee el `eventos.db` que escribe la ingesta (CU-05, RF-07)."""

import sqlite3

import pytest

from ingesta.datos import Almacen as AlmacenIngesta
from ingesta.logica import EstadoCambiado
from panel.configuracion.datos import Almacen, Antena, SensoresVistos, SensorVisto, Uso
from panel.configuracion.logica import Casa


@pytest.fixture
def casa(tmp_path):
    return Casa(Almacen(tmp_path / "casa.db"), SensoresVistos(tmp_path / "eventos.db"))


def estado(sensor, conectado=True):
    return EstadoCambiado(sensor, conectado, None, None, None, 1000)


@pytest.mark.parametrize("en_marcha", [True, False])
def test_sensores_no_registrados(casa, tmp_path, en_marcha):
    ingesta = AlmacenIngesta(tmp_path / "eventos.db")
    ingesta.aplicar([estado("c6-1"), estado("c6-2", conectado=False), estado("c6-3")])
    if not en_marcha:
        ingesta.cerrar()
    casa.registrar_sensor("c6-1", "Mesa", Uso.DETECCION, Antena.INTEGRADA)
    casa.registrar_sensor("c6-3", "Puerta", Uso.DETECCION, Antena.INTEGRADA)
    casa.cambiar_sensor("c6-3", activo=False)  # Sigue registrado aunque esté desactivado.
    assert casa.resumen().no_registrados == [SensorVisto("c6-2", False, 1000)]
    if en_marcha:
        ingesta.aplicar([estado("c6-4")])  # Leer no impide a la ingesta seguir guardando.
        ingesta.cerrar()


def romper(ruta, como):
    if como == "dañada":
        ruta.write_bytes(b"esto no es una base" * 100)
    elif como == "otra versión":
        AlmacenIngesta(ruta).cerrar()
        with sqlite3.connect(ruta) as db:
            db.execute("PRAGMA user_version = 99")


@pytest.mark.parametrize("como", ["no existe", "dañada", "otra versión"])
def test_sin_datos_de_la_ingesta_se_puede_seguir_gestionando(casa, tmp_path, como):
    romper(tmp_path / "eventos.db", como)
    salon = casa.crear_habitacion("Salón")
    casa.registrar_sensor("c6-1", "Mesa", Uso.DETECCION, Antena.INTEGRADA)
    casa.asignar("c6-1", salon.id)
    resumen = casa.resumen()
    assert resumen.no_registrados is None
    assert resumen.sensores[0].habitacion_id == salon.id
    assert (tmp_path / "eventos.db").exists() is (como != "no existe")
