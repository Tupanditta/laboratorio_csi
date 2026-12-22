import asyncio
import json

import pytest

from contratos.csi import Lote, Paquete, codificar
from panel.laboratorio import rutas
from panel.laboratorio.datos import interpretar
from panel.laboratorio.logica import RECORDADOS, Vivo
from panel.laboratorio.rutas import transmitir

ESTADO = {"conectado": True, "calibrando": False, "movimiento": True, "instante": 1}
CONFIG = {"version": "1", "parametros": {"umbral": 0.5},
          "pasos": [{"nombre": "resumen", "explicacion": "La mediana."}]}  # fmt: skip
TRAZA = {"version": "1", "instante": 7, "pasos": [{"nombre": "resumen", "valor": [0.2, None]}],
         "conclusion": "movimiento", "desde": 3}  # fmt: skip


def lectura(secuencia=0):
    return {"secuencia": secuencia, "instante": 5, "puntuacion": 0.5, "umbral": 0.4,
            "movimiento": True}  # fmt: skip


class Banco:
    def __init__(self):
        self.ahora = 1000
        self.vivo = Vivo(lambda: self.ahora)

    def recibir(self, tema, datos):
        valor = datos if isinstance(datos, bytes) else json.dumps(datos).encode()
        self.vivo.recibir(interpretar(f"lab/v1/{tema}", valor))


@pytest.fixture
def banco():
    return Banco()


def test_ficha_de_cada_sensor(banco):
    banco.recibir("sensor/c6-1/estado", ESTADO)
    banco.recibir("algoritmo/movimiento/config/c6-3", CONFIG)
    assert banco.vivo.sensores() == [
        {"id": "c6-1", "estado": ESTADO, "algoritmos": {}},
        {"id": "c6-3", "estado": None, "algoritmos": {"movimiento": CONFIG}},
    ]
    banco.recibir("algoritmo/movimiento/config/c6-3", b"")
    assert banco.vivo.sensores()[1]["algoritmos"] == {}


def test_los_datos_se_muestran_tal_cual(banco):
    banco.recibir("sensor/c6-1/lectura", lectura())
    banco.recibir("algoritmo/movimiento/traza/c6-1", TRAZA)
    lote = Lote(4, 2, (Paquete(0, -40, bytes(4)), Paquete(9, -50, b"\x01\xff\x02\x80")))
    banco.ahora = 2000
    banco.recibir("sensor/c6-1/csi", codificar(lote))
    _, datos = banco.vivo.desde("c6-1", 0)
    assert datos == {
        "hora": 2000,
        "ultimos": {"lectura": 1000, "traza:movimiento": 1000, "csi": 2000},
        "lecturas": [lectura()],
        "trazas": [{"algoritmo": "movimiento"} | TRAZA],
        "csi": [
            {"secuencia": 4, "instante": 2000, "paquetes": 2, "rssi": -50,
             "imaginaria": [1, 2], "real": [-1, -128]}
        ],
    }  # fmt: skip


def test_solo_lo_nuevo_y_solo_de_ese_sensor(banco):
    for n in range(3):
        banco.recibir("sensor/c6-1/lectura", lectura(n))
        banco.recibir("sensor/c6-2/lectura", lectura(n + 50))
    numero, datos = banco.vivo.desde("c6-1", 2)
    assert [x["secuencia"] for x in datos["lecturas"]] == [1, 2]
    assert banco.vivo.desde("c6-1", numero)[1]["lecturas"] == []


def test_un_navegador_lento_se_salta_lo_antiguo(banco):
    for n in range(RECORDADOS * 3):
        banco.recibir("sensor/c6-1/lectura", lectura(n))
    lecturas = banco.vivo.desde("c6-1", 0)[1]["lecturas"]
    assert len(lecturas) == RECORDADOS
    assert lecturas[-1]["secuencia"] == RECORDADOS * 3 - 1


@pytest.mark.parametrize(
    ("tema", "valor"),
    [("sensor/c6-1/lectura", b"{}"), ("sensor/c6-1/csi", b"roto"), ("otro", b"{}")],
)
def test_mensajes_que_no_se_entienden(banco, tema, valor):
    with pytest.raises(ValueError):
        banco.recibir(tema, valor)
    assert banco.vivo.sensores() == []


def test_flujo(banco, monkeypatch):
    monkeypatch.setattr(rutas, "ENVIAR_S", 0)
    monkeypatch.setattr(rutas, "SIN_NOVEDAD_S", 0.05)
    broker = [True]
    banco.recibir("sensor/c6-1/lectura", lectura(1))  # Anterior: no se envía.

    async def recorrer():
        flujo = transmitir(banco.vivo, "c6-1", lambda: broker[0])

        async def siguiente():
            tipo, datos = (await anext(flujo)).removesuffix("\n\n").split("\n")
            return tipo.removeprefix("event: "), json.loads(datos.removeprefix("data: "))

        assert (await siguiente())[0] == "sensor"
        tipo, datos = await siguiente()
        assert (tipo, datos["broker"], datos["lecturas"]) == ("datos", True, [])
        assert datos["ultimos"] == {"lectura": 1000}

        banco.recibir("sensor/c6-1/lectura", lectura(2))
        assert [x["secuencia"] for x in (await siguiente())[1]["lecturas"]] == [2]
        banco.recibir("sensor/c6-1/estado", ESTADO)
        assert (await siguiente()) == ("sensor", {"estado": ESTADO, "algoritmos": {}})
        broker[0] = False
        assert (await siguiente())[1]["broker"] is False
        assert (await siguiente())[1]["lecturas"] == []  # Sin novedades, avisa igualmente.
        await flujo.aclose()

    asyncio.run(asyncio.wait_for(recorrer(), 5))
