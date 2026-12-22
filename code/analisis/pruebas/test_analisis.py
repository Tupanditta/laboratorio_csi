"""Configuración, aislamiento entre algoritmos y análisis de sesiones, sin broker."""

import sqlite3

import pytest

from analisis.algoritmo import Resultado
from analisis.config import ErrorDeConfiguracion, leer
from analisis.movimiento import Movimiento
from analisis.servicio import COLA_MAXIMA, Banco, Servicio
from analisis.sesion import main
from contratos.csi import Lote, Paquete

ENTORNO = {
    "LAB_MQTT_HOST": "127.0.0.1",
    "LAB_MQTT_PUERTO": "1884",
    "LAB_MQTT_CLAVE_ANALISIS": "clave-falsa-123",
}
LOTE = Lote(0, 1, (Paquete(0, 0, b"ab"),))


def test_configuracion():
    config = leer(ENTORNO | {"LAB_MOVIMIENTO_UMBRAL": "0.2"})
    assert list(config.algoritmos) == ["movimiento"]
    assert config.algoritmos["movimiento"]().config.parametros["umbral"] == 0.2
    assert "clave-falsa-123" not in repr(config)


@pytest.mark.parametrize("falta", ENTORNO)
def test_configuracion_incompleta(falta):
    with pytest.raises(ErrorDeConfiguracion, match=falta):
        leer({k: v for k, v in ENTORNO.items() if k != falta})


@pytest.mark.parametrize(
    ("nombre", "valor"),
    [
        ("LAB_MOVIMIENTO_UMBRAL", "0"),
        ("LAB_MOVIMIENTO_UMBRAL", "nan"),
        ("LAB_MOVIMIENTO_UMBRAL", "x"),
        ("LAB_ANALISIS_ALGORITMOS", "movimiento,otro"),
        ("LAB_MQTT_PUERTO", "0"),
    ],
)
def test_configuracion_incorrecta(nombre, valor):
    with pytest.raises(ErrorDeConfiguracion):
        leer(ENTORNO | {nombre: valor})


class Falso:
    config = Movimiento().config

    def __init__(self, falla=False):
        self.falla = falla

    def recibir(self, lote, instante):
        if self.falla:
            raise ZeroDivisionError
        return Resultado((), "bien", instante)


def test_un_algoritmo_que_falla_no_detiene_a_los_demas():
    banco = Banco({"malo": lambda: Falso(True), "bueno": Falso})
    for sensor in ("s-1", "s-2"):
        assert [nombre for nombre, _ in banco.preparar(sensor)] == ["malo", "bueno"]
    resultados, retirados = banco.recibir("s-1", LOTE, 5)
    assert [(nombre, r.conclusion) for nombre, _, r in resultados] == [("bueno", "bien")]
    assert retirados == [("malo", "s-1"), ("malo", "s-2")]
    assert banco.preparar("s-1") == banco.preparar("s-2") == []
    assert len(banco.recibir("s-2", LOTE, 6)[0]) == 1


def test_si_no_da_tiempo_se_descarta_lo_mas_antiguo():
    servicio = Servicio(leer(ENTORNO))
    servicio._encolar(None)
    for n in range(COLA_MAXIMA + 5):
        servicio._encolar(("s-1", LOTE, n))
    cola = [servicio._cola.get_nowait() for _ in range(COLA_MAXIMA)]
    assert None in cola  # El aviso de conexión no se pierde.
    instantes = [elemento[2] for elemento in cola if elemento is not None]
    assert instantes == sorted(instantes) and instantes[-1] >= COLA_MAXIMA


# --- Análisis de una sesión ---


def test_sesion_que_no_se_puede_leer(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LAB_DIR_DATOS", str(tmp_path))
    assert main(["1"]) == 1
    assert not (tmp_path / "captura.db").exists()
    with sqlite3.connect(tmp_path / "captura.db") as db:
        db.execute("PRAGMA user_version = 99")
    assert main(["1"]) == 1
    assert main(["1", "--umbral", "-1"]) == 1
    errores = capsys.readouterr().err
    assert "No se puede leer" in errores and "99" in errores and "umbral" in errores
