from itertools import count

import pytest

from ingesta.logica import (
    Campo,
    Dato,
    EstadoCambiado,
    EventoAbierto,
    EventoCerrado,
    Incidencia,
    IncidenciaRegistrada,
    Ingesta,
    Lectura,
    SensorGuardado,
    UmbralCambiado,
)


class Banco:
    """Maneja el tiempo y acumula los cambios, para escribir las pruebas como un guion."""

    def __init__(self, guardados=(), ahora=1_000_000):
        numeros = count(1)
        self.ahora = ahora
        self.logica = Ingesta(guardados, ahora, lambda: f"e{next(numeros)}")
        self.cambios = []

    def recibir(self, campo, valor, sensor="s", retenido=False):
        self.cambios += self.logica.recibir(Dato(sensor, campo, valor), retenido, self.ahora)
        return self

    def esperar(self, ms):
        self.ahora += ms
        self.cambios += self.logica.revisar(self.ahora)
        return self

    def leer(self, segundos, puntuacion=0.8, sensor="s"):
        for _ in range(int(segundos * 4)):
            self.esperar(250).recibir(Campo.PUNTUACION, puntuacion, sensor)
        return self

    def lista(self, *, conectado=True):
        """Placa conectada, calibrada y sin movimiento."""
        self.recibir(Campo.CONEXION, conectado).recibir(Campo.CALIBRANDO, False)
        return self.recibir(Campo.MOVIMIENTO, False)

    def de_tipo(self, tipo):
        return [c for c in self.cambios if isinstance(c, tipo)]

    @property
    def motivos(self):
        return [c.motivo for c in self.de_tipo(EventoCerrado)]

    @property
    def estado(self):
        ultimo = self.de_tipo(EstadoCambiado)[-1]
        return ultimo.conectado, ultimo.calibrando, ultimo.movimiento

    @property
    def incidencias(self):
        return [c.tipo for c in self.de_tipo(IncidenciaRegistrada)]


def test_un_inicio_y_un_fin_son_un_evento():
    b = Banco().lista().recibir(Campo.MOVIMIENTO, True)
    inicio = b.ahora
    b.leer(1, 0.6).leer(1, 0.8).recibir(Campo.MOVIMIENTO, False)
    assert b.de_tipo(EventoAbierto) == [EventoAbierto("e1", "s", inicio, False)]
    (cierre,) = b.de_tipo(EventoCerrado)
    assert (cierre.fin - inicio, cierre.motivo) == (2000, "normal")
    assert (cierre.media, cierre.maxima) == (pytest.approx(0.7), 0.8)
    assert b.estado == (True, False, False)


def test_inicios_y_fines_repetidos_no_cuentan():
    b = Banco().lista()
    for valor in (True, True, False, False):
        b.recibir(Campo.MOVIMIENTO, valor)
    assert len(b.de_tipo(EventoAbierto)) == len(b.de_tipo(EventoCerrado)) == 1


def test_desconexion_y_calibracion_cierran_y_dejan_desconocido():
    b = Banco().lista().recibir(Campo.MOVIMIENTO, True).recibir(Campo.CALIBRANDO, True)
    assert (b.motivos, b.estado) == (["calibracion"], (True, True, None))
    b.recibir(Campo.MOVIMIENTO, True)  # Mientras calibra no se acepta.
    assert len(b.de_tipo(EventoAbierto)) == 1
    b.recibir(Campo.CALIBRANDO, False).recibir(Campo.MOVIMIENTO, True)
    b.recibir(Campo.CONEXION, False)
    assert (b.motivos, b.estado) == (["calibracion", "sin_conexion"], (False, None, None))
    assert b.incidencias == [
        Incidencia.CONECTADO,
        Incidencia.CALIBRACION_INICIO,
        Incidencia.CALIBRACION_FIN,
        Incidencia.DESCONECTADO,
    ]


def test_un_sensor_no_altera_a_otro():
    b = Banco().lista().recibir(Campo.MOVIMIENTO, True)
    b.recibir(Campo.CONEXION, True, "otro").recibir(Campo.CONEXION, False, "otro")
    assert b.motivos == []


def test_sin_conexion_confirmada_no_se_aceptan_datos():
    b = Banco().recibir(Campo.MOVIMIENTO, True).recibir(Campo.PUNTUACION, 0.9)
    assert b.cambios == []


def test_sin_lecturas_pasa_a_desconocido_y_se_recupera():
    b = Banco().lista().recibir(Campo.MOVIMIENTO, True).leer(2).esperar(9_900)
    assert b.motivos == []
    b.esperar(100)
    assert (b.motivos, b.estado) == (["sin_conexion"], (True, False, None))
    # La placa solo avisa de los cambios: al volver las lecturas sigue habiendo movimiento.
    b.leer(1)
    assert b.de_tipo(EventoAbierto)[-1].estimado is True
    assert b.estado == (True, False, True)
    # El corte queda registrado una vez, para que no parezca una habitación tranquila.
    assert b.incidencias == [
        Incidencia.CONECTADO,
        Incidencia.DESCONECTADO,
        Incidencia.CONECTADO,
    ]


def test_sin_lecturas_y_despues_sin_conexion_es_un_solo_corte():
    b = Banco().lista().esperar(10_000).esperar(10_000).recibir(Campo.CONEXION, False)
    b.recibir(Campo.CONEXION, True)
    assert b.incidencias == [
        Incidencia.CONECTADO,
        Incidencia.DESCONECTADO,
        Incidencia.CONECTADO,
    ]


def test_sin_lecturas_se_recupera_con_un_aviso_de_movimiento():
    b = Banco().lista().esperar(10_000).recibir(Campo.MOVIMIENTO, False)
    assert b.incidencias[-1] is Incidencia.CONECTADO


def test_la_calibracion_no_cuenta_como_falta_de_lecturas():
    b = Banco().lista().recibir(Campo.CALIBRANDO, True).esperar(30_000)
    b.recibir(Campo.CALIBRANDO, False).recibir(Campo.MOVIMIENTO, True).esperar(5_000)
    assert b.motivos == []


# --- Mensajes retenidos (tabla de base_datos.md, sección 5) ---

EN_CURSO = SensorGuardado("s", True, False, 999_000, "viejo", 990_000, 0.5, 0.6)
SIN_EVENTO = SensorGuardado("s", True, False, 999_000)
RETENIDOS = [
    (Campo.MOVIMIENTO, None),
    (Campo.PUNTUACION, 0.9),
    (Campo.CALIBRANDO, False),
    (Campo.CONEXION, True),
]


def con_retenidos(guardado, movimiento, conectado=True, orden=1, calibrando=False):
    b = Banco([guardado])
    valores = {
        Campo.MOVIMIENTO: movimiento,
        Campo.CONEXION: conectado,
        Campo.CALIBRANDO: calibrando,
    }
    for campo, valor in RETENIDOS[::orden]:
        b.recibir(campo, valores.get(campo, valor), retenido=True)
    return b.esperar(500)


@pytest.mark.parametrize("orden", [1, -1])
class TestRetenidos:
    def test_on_con_evento_continua(self, orden):
        b = con_retenidos(EN_CURSO, True, orden=orden)
        assert not b.de_tipo(EventoAbierto) and not b.de_tipo(EventoCerrado)
        b.recibir(Campo.MOVIMIENTO, False)
        assert [c.evento_id for c in b.de_tipo(EventoCerrado)] == ["viejo"]
        assert b.motivos == ["normal"]

    def test_on_sin_evento_abre_con_inicio_estimado(self, orden):
        b = con_retenidos(SIN_EVENTO, True, orden=orden)
        assert [c.estimado for c in b.de_tipo(EventoAbierto)] == [True]

    def test_off_con_evento_lo_recupera(self, orden):
        assert con_retenidos(EN_CURSO, False, orden=orden).motivos == ["recuperacion"]

    def test_off_sin_evento_solo_actualiza(self, orden):
        b = con_retenidos(SIN_EVENTO, False, orden=orden)
        assert [type(c) for c in b.cambios] == [EstadoCambiado]

    def test_desconectado_ignora_el_movimiento(self, orden):
        b = con_retenidos(SIN_EVENTO, True, conectado=False, orden=orden)
        assert not b.de_tipo(EventoAbierto)
        assert b.estado == (False, None, None)

    def test_calibrando_ignora_el_movimiento(self, orden):
        b = con_retenidos(EN_CURSO, True, orden=orden, calibrando=True)
        assert (b.motivos, b.de_tipo(EventoAbierto)) == (["calibracion"], [])


def test_un_mensaje_nuevo_aplica_antes_los_retenidos():
    b = Banco([EN_CURSO])
    b.recibir(Campo.MOVIMIENTO, True, retenido=True).recibir(Campo.CONEXION, True, retenido=True)
    b.recibir(Campo.MOVIMIENTO, False)
    assert b.motivos == ["normal"]


# --- Reinicios y pérdida del broker ---


def test_al_reiniciar_no_se_repiten_incidencias():
    assert con_retenidos(EN_CURSO, True).incidencias == []


@pytest.mark.parametrize("movimiento", [True, False])
def test_el_tiempo_parada_queda_registrado(movimiento):
    guardado = SensorGuardado("s", True, False, 400_000, movimiento=movimiento)
    b = con_retenidos(guardado, movimiento)
    assert b.de_tipo(IncidenciaRegistrada) == [
        IncidenciaRegistrada("s", Incidencia.DESCONECTADO, 400_000),
        IncidenciaRegistrada("s", Incidencia.CONECTADO, 1_000_500),
    ]


@pytest.mark.parametrize(
    "guardado",
    [
        SensorGuardado("s", True, False, 991_000, movimiento=False),  # Un reinicio corto.
        SensorGuardado("s", True, None, 400_000),  # La de laboratorio no envía lecturas.
        SensorGuardado("s", True, False, 2_000_000, movimiento=False),  # Reloj atrasado.
    ],
)
def test_no_se_inventan_cortes_al_reiniciar(guardado):
    assert con_retenidos(guardado, None).incidencias == []


def test_reiniciar_durante_un_corte_no_lo_repite():
    guardado = SensorGuardado("s", True, False, 400_000, conexion_registrada=False)
    b = Banco([guardado]).esperar(5_000)
    assert b.incidencias == []
    b.recibir(Campo.CONEXION, True)
    assert b.incidencias == [Incidencia.CONECTADO]


def test_al_reiniciar_la_media_conserva_su_peso():
    guardado = SensorGuardado("s", True, False, 1_000_000, "viejo", 990_000, 0.6, 0.7)
    b = con_retenidos(guardado, True).leer(10, 0.8).recibir(Campo.MOVIMIENTO, False)
    (cierre,) = b.de_tipo(EventoCerrado)
    assert (cierre.media, cierre.maxima) == (pytest.approx(0.7), 0.8)


def test_sensor_del_que_no_se_sabe_nada_tras_reiniciar():
    b = Banco([EN_CURSO]).esperar(4_999)
    assert b.cambios == []
    b.esperar(1)
    assert (b.motivos, b.estado) == (["sin_conexion"], (False, None, None))
    assert b.incidencias == [Incidencia.DESCONECTADO]


def test_conexion_nueva_durante_el_reinicio_cierra_lo_anterior():
    assert Banco([EN_CURSO]).recibir(Campo.CONEXION, True).motivos == ["sin_conexion"]


def test_perder_el_broker_desconecta_a_todos():
    b = Banco().lista().recibir(Campo.MOVIMIENTO, True)
    b.cambios += b.logica.broker_perdido(b.ahora)
    assert (b.motivos, b.estado) == (["sin_conexion"], (False, None, None))
    b.esperar(60_000)
    b.logica.broker_conectado(b.ahora)
    for campo in (Campo.MOVIMIENTO, Campo.CONEXION):
        b.recibir(campo, True, retenido=True)
    b.esperar(500)
    assert b.de_tipo(EventoAbierto)[-1].estimado is True
    assert b.incidencias == [
        Incidencia.CONECTADO,
        Incidencia.DESCONECTADO,
        Incidencia.CONECTADO,
    ]


def test_el_fin_nunca_es_anterior_al_inicio():
    futuro = SensorGuardado("s", True, False, 2_000_000, "viejo", 2_000_000)
    (cierre,) = con_retenidos(futuro, False).de_tipo(EventoCerrado)
    assert cierre.fin == 2_000_000


def test_lecturas_numeradas_y_estado_guardado_una_vez_por_segundo():
    b = Banco().lista().recibir(Campo.UMBRAL, 0.5)
    antes = len(b.de_tipo(EstadoCambiado))
    b.leer(10, 0.1)
    lecturas = b.de_tipo(Lectura)
    assert [x.secuencia for x in lecturas] == list(range(40))
    assert {(x.umbral, x.movimiento) for x in lecturas} == {(0.5, False)}
    periodicos = b.de_tipo(EstadoCambiado)[antes:]
    assert len(periodicos) == 10
    assert not any(c.publicar for c in periodicos)


def test_el_umbral_se_publica_al_conocerlo_y_cuando_cambia():
    banco = Banco().recibir(Campo.UMBRAL, 0.4)  # Sin conexión confirmada, no cuenta.
    banco.lista()
    for umbral in (0.5, 0.5, 0.6):
        banco.recibir(Campo.UMBRAL, umbral)
    assert [c.umbral for c in banco.de_tipo(UmbralCambiado)] == [0.5, 0.6]


def test_el_umbral_se_publica_de_nuevo_si_se_pierde_el_broker():
    banco = Banco().lista().recibir(Campo.UMBRAL, 0.5)
    banco.logica.broker_perdido(banco.ahora)
    for campo, valor in ((Campo.UMBRAL, 0.5), (Campo.CONEXION, True)):
        banco.recibir(campo, valor, retenido=True)
    banco.esperar(1000)
    assert [c.umbral for c in banco.de_tipo(UmbralCambiado)] == [0.5, 0.5]
