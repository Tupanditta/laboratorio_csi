import json

import pytest

from panel import VERSION
from panel.comun.casa import CasaIlegible, SensorDeCasa
from panel.salud.datos import EventosIlegibles, Visto
from panel.salud.logica import AFECTA, Estado, Salud

AHORA = 1_000_000
MESA = SensorDeCasa("Mesa", "integrada", "Salón", "deteccion")


class Banco:
    conectada_desde = 0

    def __init__(self):
        self.ahora, self.casa, self.vistos = AHORA, {}, {}
        self.salud = Salud(lambda: self.casa, lambda: self.vistos, lambda: self.ahora)
        self.salud.conexion = self

    def llega(self, modulo, estado="funciona", instante=AHORA):
        datos = {"estado": estado, "version": "1.2", "instante": instante}
        self.salud.recibir(f"lab/v1/salud/{modulo}", json.dumps(datos).encode(), False)

    def modulos(self):
        return {m.nombre: m for m in self.salud.informe().modulos}

    def sensor(self, visto, sensor=MESA):
        self.casa, self.vistos = {"c6-1": sensor}, {"c6-1": visto} if visto else {}
        (ficha,) = self.salud.informe().sensores
        assert (ficha.id, ficha.nombre, ficha.habitacion) == ("c6-1", "Mesa", "Salón")
        return ficha.estado, ficha.ultima_senal, ficha.detalle


@pytest.fixture
def banco():
    return Banco()


# --- Módulos ---


def test_uno_caido_y_los_demas_funcionan(banco):
    banco.llega("ingesta", instante=AHORA - 5)
    banco.llega("analisis")
    banco.llega("captura", instante=AHORA - 50)
    banco.llega("captura", "caido", AHORA - 9000)  # Con la hora de su conexión.
    modulos = banco.modulos()
    assert list(modulos) == ["ingesta", "captura", "analisis", "panel"]
    assert [m.estado for m in modulos.values()] == ["funciona", "caido", "funciona", "funciona"]
    captura = modulos["captura"]
    assert (captura.ultima_senal, captura.version) == (AHORA - 50, "1.2")
    assert captura.afecta == AFECTA["captura"]
    assert modulos["ingesta"].afecta is None
    assert modulos["panel"].version == VERSION


def test_un_modulo_bloqueado_deja_de_avisar(banco):
    banco.llega("ingesta")
    banco.ahora += 29_999
    assert banco.modulos()["ingesta"].estado is Estado.FUNCIONA
    banco.ahora += 1
    assert banco.modulos()["ingesta"].estado is Estado.CAIDO


def test_al_volver_el_broker_se_les_da_tiempo(banco):
    banco.llega("ingesta", instante=AHORA - 60_000)
    banco.conectada_desde = AHORA - 14_999
    assert {banco.modulos()[m].estado for m in ("ingesta", "captura")} == {Estado.DESCONOCIDO}
    banco.conectada_desde -= 1
    assert {banco.modulos()[m].estado for m in ("ingesta", "captura")} == {Estado.CAIDO}


def test_sin_broker_no_se_sabe_nada_de_los_demas(banco):
    banco.llega("ingesta")
    banco.llega("captura", "caido")
    banco.conectada_desde = None
    banco.ahora += 700
    banco.vistos = {"c6-1": Visto(False, None, None, 500, 500)}
    banco.casa = {"c6-1": MESA}
    informe = banco.salud.informe()
    assert (informe.broker, informe.broker_ultima_senal) == ("caido", AHORA)
    assert [m.estado for m in informe.modulos] == ["desconocido"] * 3 + ["funciona"]
    assert not any(m.afecta for m in informe.modulos)
    assert informe.sensores[0].estado is Estado.DESCONOCIDO


def test_el_simulador_solo_mientras_funciona(banco):
    banco.llega("alertas")  # Aún no existe: no se muestra.
    banco.llega("simulador")
    assert "simulador" in banco.modulos() and "alertas" not in banco.modulos()
    banco.llega("simulador", "caido")
    assert "simulador" not in banco.modulos()
    banco.llega("simulador")
    banco.salud.recibir("lab/v1/salud/simulador", b"", False)  # Se despide.
    assert "simulador" not in banco.modulos()


# --- Sensores ---


@pytest.mark.parametrize(
    ("visto", "esperado"),
    [
        (Visto(True, False, True, AHORA - 9, 5), ("funciona", AHORA - 9, None)),
        (Visto(True, True, None, AHORA - 9, 5), ("funciona", AHORA - 9, "Calibrando")),
        (Visto(False, None, None, AHORA, 5), ("caido", 5, None)),
        (Visto(True, False, None, AHORA, 5),
         ("caido", 5, "Está conectado, pero no envía lecturas")),
        # `ingesta` avisa de que funciona, pero no consigue guardar.
        (Visto(True, False, False, AHORA - 15_001, 5), ("desconocido", AHORA - 15_001, None)),
        (None, ("caido", None, "Nunca ha dado señal")),
    ],
)  # fmt: skip
def test_sensor(banco, visto, esperado):
    banco.llega("ingesta")
    assert banco.sensor(visto) == esperado


def test_la_placa_de_laboratorio_no_envia_lecturas(banco):
    banco.llega("ingesta")
    placa = MESA._replace(uso="laboratorio")
    assert banco.sensor(Visto(True, None, None, 7, None), placa) == ("funciona", AHORA, None)
    assert banco.sensor(Visto(False, None, None, 7, 6), placa) == ("caido", 6, None)


def test_sin_ingesta_no_se_sabe_nada_de_los_sensores(banco):
    banco.llega("ingesta", "caido")
    assert banco.sensor(Visto(True, False, True, AHORA, 5))[0] is Estado.DESCONOCIDO
    assert banco.sensor(None)[0] is Estado.DESCONOCIDO


@pytest.mark.parametrize("error", [CasaIlegible, EventosIlegibles])
def test_sin_bases_se_siguen_viendo_los_modulos(banco, error):
    def falla():
        raise error("no está")

    banco.salud._vistos = falla
    banco.llega("ingesta")
    informe = banco.salud.informe()
    assert informe.sensores is None
    assert informe.modulos[0].estado is Estado.FUNCIONA
