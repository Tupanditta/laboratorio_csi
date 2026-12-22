"""El sensor simulado que envía CSI en bruto."""

from functools import cache
from itertools import takewhile
from random import Random
from statistics import mean, median, stdev

import pytest

from contratos import temas
from contratos.csi import LoteInvalido, decodificar
from simulador.canal import ACTIVAS, Canal
from simulador.escenarios import CSI_INVALIDOS, ESCENARIOS, LABORATORIO, Tipo, generar


def generadas(escenario, sensor=LABORATORIO, segundos=90):
    return list(takewhile(lambda a: a.ms <= segundos * 1000, generar(escenario, sensor, 1)))


acciones = cache(generadas)  # Generar la señal es lo más lento de estas pruebas.


def lotes(lista):
    return [(a.ms, decodificar(a.valor)) for a in lista if a.tipo is Tipo.PUBLICAR and a.valido]


def variacion(lotes):
    """Cuánto cambia cada subportadora, sin contar los cambios de ganancia."""
    normalizados = []
    for lote in lotes:
        for paquete in lote.paquetes:
            v = [b - 256 if b > 127 else b for b in paquete.csi]
            amplitudes = [abs(complex(v[2 * n + 1], v[2 * n])) for n in ACTIVAS]
            media = mean(amplitudes)
            normalizados.append([a / media for a in amplitudes])
    return median(stdev(columna) for columna in zip(*normalizados, strict=True))


@pytest.mark.parametrize("escenario", ESCENARIOS)
def test_solo_envia_csi_y_siempre_lo_mismo(escenario):
    lista = acciones(escenario)
    assert lista == generadas(escenario)
    enviado = [a for a in lista if a.tipo is Tipo.PUBLICAR]
    assert {a.tema for a in enviado} == {temas.de_placa(LABORATORIO, temas.CSI_BRUTO)}
    assert not any(a.retenido for a in enviado)
    assert [a.ms for a in lista] == sorted(a.ms for a in lista)


def test_cuatro_lotes_y_cien_paquetes_por_segundo():
    recibidos = lotes(acciones("tranquila", segundos=20))
    assert [lote.secuencia for _, lote in recibidos] == list(range(80))
    instantes = [p.instante_us for _, lote in recibidos for p in lote.paquetes]
    assert len(instantes) == 2000
    assert instantes == sorted(set(instantes)) and instantes[-1] < 20_000_000


@pytest.mark.parametrize("semilla", range(3))
def test_el_movimiento_hace_variar_la_senal(semilla):
    canal = Canal(Random(semilla))

    def medir(hay_alguien):
        tramo = [canal.lote(n, n * 250, 250, hay_alguien) for n in range(20)]
        return variacion(tramo[4:])  # Sin el primer segundo, que es de transición.

    antes, durante, despues = medir(False), medir(True), medir(False)
    assert durante > 3 * max(antes, despues)


@pytest.mark.parametrize("escenario", ["movimiento", "calibracion", "desconexion", "retenidos"])
def test_ve_lo_mismo_que_el_sensor_de_su_habitacion(escenario):
    """Se apaga a la vez que sim-1 y su señal cambia cuando sim-1 detecta movimiento."""
    pareja, laboratorio = acciones(escenario, "sim-1"), acciones(escenario)

    def apagados(lista):
        return [(a.ms, a.tipo) for a in lista if a.tipo is not Tipo.PUBLICAR]

    assert apagados(laboratorio) == apagados(pareja)

    estados, estado = {}, None
    for a in pareja:
        if a.tema.endswith(temas.MOTION):
            estado = a.valor
        elif a.tema.endswith(temas.CALIBRATING):
            estado = None
        elif a.tema.endswith(temas.MOVEMENT):
            estados[a.ms] = estado
    por_estado = {b"ON": [], b"OFF": []}
    for ms, lote in lotes(laboratorio):
        # Solo tramos estables: ESPectre tarda hasta un segundo en confirmar un cambio.
        cerca = {estados.get(ms + 250 * n) for n in range(-4, 5)}
        if len(cerca) == 1 and None not in cerca:
            por_estado[cerca.pop()].append(variacion([lote]))
    assert len(por_estado[b"ON"]) > 5 and len(por_estado[b"OFF"]) > 5
    assert median(por_estado[b"ON"]) > 1.5 * median(por_estado[b"OFF"])


def test_la_secuencia_vuelve_a_empezar_tras_un_apagon():
    secuencias = [lote.secuencia for _, lote in lotes(acciones("desconexion", segundos=120))]
    assert secuencias.count(0) == 2


def test_lotes_invalidos():
    lista = acciones("invalidos")
    assert [a for a in lista if a.valido] == acciones("movimiento")
    malos = [a.valor for a in lista if not a.valido]
    assert set(malos) == {valor for _, valor in CSI_INVALIDOS}
    for valor in set(malos):
        with pytest.raises(LoteInvalido):
            decodificar(valor)
