import math
from random import Random

import numpy as np
import pytest

from analisis.movimiento import Movimiento, Parametros
from analisis.movimiento.logica import PASOS, VUELTA_US, amplitudes, filtrar, normalizar, variacion
from contratos.csi import Lote, Paquete

SUBPORTADORAS = 8  # La primera no lleva señal, como las de los bordes en la placa.


class Placa:
    """Señal mínima: amplitud fija con ruido, que oscila si hay movimiento."""

    def __init__(self, reloj_us=0, subportadoras=SUBPORTADORAS):
        self.azar, self.reloj_us, self.secuencia = Random(1), reloj_us, 0
        self.subportadoras = subportadoras

    def lote(self, movimiento, paquetes=25, ganancia=False, vacio=False):
        enviados = []
        for _ in range(paquetes):
            self.reloj_us += 10_000
            fuerza = self.azar.choice([0.7, 1.3]) if ganancia else 1
            csi = bytearray(2 * self.subportadoras)
            for n in range(1, self.subportadoras):
                fase = self.reloj_us / 1e6 * 2 * math.pi * 5 + n
                real = 50 + self.azar.gauss(0, 1) + (15 * math.sin(fase) if movimiento else 0)
                csi[2 * n + 1] = 0 if vacio else round(real * fuerza) & 0xFF
            enviados.append(Paquete(self.reloj_us % VUELTA_US, -50, bytes(csi)))
        self.secuencia += 1
        return Lote(self.secuencia, self.subportadoras, tuple(enviados))


def evaluar(algoritmo, placa, movimiento, lotes, inicio=0, **opciones):
    return [
        algoritmo.recibir(placa.lote(movimiento, **opciones), inicio + n * 250)
        for n in range(lotes)
    ]


def conclusiones(resultados):
    return [r.conclusion if r else None for r in resultados]


def paso(resultado, nombre):
    return {p.nombre: p.valor for p in resultado.pasos}[nombre]


# --- Cada paso por separado ---


def test_amplitud():
    csi = bytes([3, 4, 0, 0, 0x80, 0])  # Parte imaginaria y real: 3+4, 0 y -128
    lote = Lote(0, 3, (Paquete(0, 0, csi),))
    assert amplitudes(lote).tolist() == [[5, 0, 128]]


def test_normalizar_quita_la_ganancia():
    fila = np.array([1.0, 2.0, 3.0])
    assert np.allclose(normalizar(np.array([fila, fila * 7])), [fila / 2, fila / 2])


def test_filtrar_sustituye_solo_lo_anomalo():
    valores = np.array([[1.0], [1.1], [0.9], [9.0], [1.0], [1.1], [0.9]])
    filtrados, cambiados = filtrar(valores, 5, 3)
    assert cambiados == 1
    assert filtrados[3, 0] == pytest.approx(1.0, abs=0.11)
    assert np.delete(filtrados, 3).tolist() == np.delete(valores, 3).tolist()


def test_variacion_es_relativa():
    valores = np.array([[1.0, 10.0], [3.0, 30.0]])
    assert variacion(valores).tolist() == [0.5, 0.5]


# --- El algoritmo completo ---


def test_no_concluye_nada_hasta_tener_una_ventana():
    resultados = evaluar(Movimiento(), Placa(), False, 5)
    assert conclusiones(resultados) == [None] * 3 + ["sin_movimiento"] * 2


def test_exige_confirmaciones_para_cambiar():
    algoritmo, placa = Movimiento(), Placa()
    evaluar(algoritmo, placa, False, 8)
    con = evaluar(algoritmo, placa, True, 12, inicio=10_000)
    cambio = conclusiones(con).index("movimiento")
    assert cambio >= 2 and conclusiones(con)[cambio:] == ["movimiento"] * (12 - cambio)
    assert [paso(r, "decision") for r in con[: cambio + 1]][-3:] == [1, 2, 0]
    assert {r.desde for r in con[cambio:]} == {10_000 + cambio * 250}

    sin = conclusiones(evaluar(algoritmo, placa, False, 12, inicio=20_000))
    vuelta = sin.index("sin_movimiento")
    assert vuelta >= 3 and sin[vuelta:] == ["sin_movimiento"] * (12 - vuelta)


def test_los_cambios_de_ganancia_no_son_movimiento():
    resultados = evaluar(Movimiento(), Placa(), False, 20, ganancia=True)
    assert set(conclusiones(resultados[3:])) == {"sin_movimiento"}


def test_los_pasos_explican_la_conclusion():
    algoritmo = Movimiento()
    resultado = evaluar(algoritmo, Placa(), True, 6)[-1]
    nombres = [nombre for nombre, _ in PASOS]
    assert [p.nombre for p in resultado.pasos] == nombres
    assert [p.nombre for p in algoritmo.config.pasos] == nombres
    variaciones = paso(resultado, "variacion")
    assert len(variaciones) == SUBPORTADORAS and variaciones[0] is None
    assert np.median(variaciones[1:]) == pytest.approx(paso(resultado, "resumen"), abs=1e-4)
    assert paso(resultado, "resumen") > algoritmo.config.parametros["umbral"]


def test_mismos_datos_mismos_resultados():
    assert evaluar(Movimiento(), Placa(), True, 20) == evaluar(Movimiento(), Placa(), True, 20)


def test_el_reloj_de_la_placa_da_la_vuelta():
    normal = evaluar(Movimiento(), Placa(), False, 20)
    vuelta = evaluar(Movimiento(), Placa(VUELTA_US - 2_000_000), False, 20)
    assert conclusiones(normal) == conclusiones(vuelta)


@pytest.mark.parametrize("otra", [Placa, lambda: Placa(subportadoras=4)])
def test_si_la_placa_se_reinicia_empieza_de_nuevo(otra):
    algoritmo = Movimiento()
    evaluar(algoritmo, Placa(), True, 10)
    assert conclusiones(evaluar(algoritmo, otra(), False, 5)) == [None] * 3 + ["sin_movimiento"] * 2


def test_un_hueco_largo_no_mezcla_senales_distintas():
    algoritmo, placa = Movimiento(), Placa()
    evaluar(algoritmo, placa, False, 10)
    placa.reloj_us += 5_000_000
    assert conclusiones(evaluar(algoritmo, placa, False, 4))[:3] == [None] * 3


def test_como_mucho_cuatro_evaluaciones_por_segundo():
    algoritmo, placa = Movimiento(), Placa()
    evaluar(algoritmo, placa, False, 10)
    resultados = evaluar(algoritmo, placa, False, 50, paquetes=5)  # 2,5 s en lotes de 50 ms
    assert sum(r is not None for r in resultados) == 10


def test_paquetes_sin_senal():
    assert conclusiones(evaluar(Movimiento(), Placa(), False, 8, vacio=True)) == [None] * 8


def test_el_umbral_es_configurable():
    exigente = Movimiento(Parametros(umbral=0.9))
    assert set(conclusiones(evaluar(exigente, Placa(), True, 12)[3:])) == {"sin_movimiento"}
