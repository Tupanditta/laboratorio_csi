"""Reglas que convierten los datos de los sensores en estados y eventos.

Sin MQTT, SQLite ni reloj: cada llamada recibe la hora (milisegundos en UTC) y
devuelve los cambios que hay que guardar o publicar, en orden.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4

EVALUACION_MS = 250  # Cada cuánto publica ESPectre la puntuación.
SIN_LECTURAS_MS = 10_000  # Conectado pero sin puntuación: no se sabe si hay movimiento.
SIN_NOTICIAS_MS = 5_000  # Plazo para saber si un sensor conocido sigue conectado.
AGRUPAR_RETENIDOS_MS = 500
GUARDAR_PUNTUACION_MS = 1_000


class Campo(StrEnum):
    """En el orden en que se aplican los valores retenidos."""

    CONEXION = "conexion"
    CALIBRANDO = "calibrando"
    UMBRAL = "umbral"
    MOVIMIENTO = "movimiento"
    PUNTUACION = "puntuacion"


@dataclass(frozen=True)
class Dato:
    sensor_id: str
    campo: Campo
    valor: bool | float


class Motivo(StrEnum):
    NORMAL = "normal"
    SIN_CONEXION = "sin_conexion"
    CALIBRACION = "calibracion"
    RECUPERACION = "recuperacion"


class Incidencia(StrEnum):
    CONECTADO = "conectado"
    DESCONECTADO = "desconectado"
    CALIBRACION_INICIO = "calibracion_inicio"
    CALIBRACION_FIN = "calibracion_fin"


# --- Cambios que produce la lógica ---


@dataclass(frozen=True)
class EstadoCambiado:
    """`publicar` es falso cuando solo ha cambiado la puntuación."""

    sensor_id: str
    conectado: bool
    calibrando: bool | None
    movimiento: bool | None
    puntuacion: float | None
    instante: int
    publicar: bool = True


@dataclass(frozen=True)
class EventoAbierto:
    evento_id: str
    sensor_id: str
    inicio: int
    estimado: bool


@dataclass(frozen=True)
class EventoActualizado:
    evento_id: str
    media: float | None
    maxima: float | None


@dataclass(frozen=True)
class EventoCerrado:
    evento_id: str
    sensor_id: str
    fin: int
    motivo: Motivo
    media: float | None
    maxima: float | None


@dataclass(frozen=True)
class IncidenciaRegistrada:
    sensor_id: str
    tipo: Incidencia
    instante: int


@dataclass(frozen=True)
class Lectura:
    sensor_id: str
    secuencia: int
    instante: int
    puntuacion: float
    umbral: float | None
    movimiento: bool | None


@dataclass(frozen=True)
class UmbralCambiado:
    """No se guarda: solo se publica como configuración de ESPectre."""

    sensor_id: str
    umbral: float


Cambio = (
    EstadoCambiado
    | EventoAbierto
    | EventoActualizado
    | EventoCerrado
    | IncidenciaRegistrada
    | Lectura
    | UmbralCambiado
)


@dataclass(frozen=True)
class SensorGuardado:
    """Lo que se sabía de un sensor antes de reiniciar."""

    sensor_id: str
    conectado: bool
    calibrando: bool | None
    actualizado_en: int
    evento_id: str | None = None
    inicio: int = 0
    media: float | None = None
    maxima: float | None = None
    movimiento: bool | None = None
    conexion_registrada: bool | None = None  # Según la última incidencia


@dataclass
class _Evento:
    id: str
    inicio: int
    suma: float = 0
    cuenta: int = 0
    maxima: float | None = None

    @property
    def media(self) -> float | None:
        return min(1.0, self.suma / self.cuenta) if self.cuenta else None

    def anotar(self, puntuacion: float) -> None:
        self.suma += puntuacion
        self.cuenta += 1
        self.maxima = puntuacion if self.maxima is None else max(self.maxima, puntuacion)


@dataclass
class _Sensor:
    id: str
    conectado: bool | None = None  # None: aún no hay noticias desde el arranque.
    calibrando: bool | None = None
    movimiento: bool | None = None
    puntuacion: float | None = None
    umbral: float | None = None
    umbral_publicado: float | None = None
    comunicado: bool | None = None  # Último movimiento que dijo la placa.
    evento: _Evento | None = None
    secuencia: int = 0
    ultima_lectura: int = 0
    guardado_en: int = 0
    # Últimas incidencias registradas, para no repetirlas al reiniciar.
    conexion_registrada: bool | None = None
    calibracion_registrada: bool | None = None
    notificado: tuple[bool | None, ...] | None = None
    retenidos: dict[Campo, bool | float] = field(default_factory=dict)
    retenidos_en: int = 0


class Ingesta:
    def __init__(
        self,
        guardados: Iterable[SensorGuardado],
        ahora: int,
        nuevo_id: Callable[[], str] = lambda: str(uuid4()),
    ):
        self._nuevo_id = nuevo_id
        self._desde = ahora
        self._cambios: list[Cambio] = []
        self._sensores = {g.sensor_id: self._restaurar(g, ahora) for g in guardados}

    def _restaurar(self, guardado: SensorGuardado, ahora: int) -> _Sensor:
        registrada = guardado.conexion_registrada
        sensor = _Sensor(
            guardado.sensor_id,
            conexion_registrada=guardado.conectado if registrada is None else registrada,
            calibracion_registrada=guardado.calibrando,
        )
        # Con el movimiento conocido se guarda cada segundo: así se sabe cuándo se paró la
        # ingesta. Sin registrarlo, ese tiempo parecería tranquilo en el histórico.
        parada = ahora - guardado.actualizado_en >= SIN_LECTURAS_MS
        if guardado.movimiento is not None and parada:
            self._registrar_conexion(sensor, False, guardado.actualizado_en)
        if guardado.evento_id is not None:
            sensor.evento = _Evento(guardado.evento_id, guardado.inicio, maxima=guardado.maxima)
            if guardado.media is not None:
                # No se guarda cuántas lecturas hubo: se estima por la duración, para que la
                # media anterior siga pesando lo que le corresponde.
                duracion = guardado.actualizado_en - guardado.inicio
                sensor.evento.cuenta = max(1, duracion // EVALUACION_MS)
                sensor.evento.suma = guardado.media * sensor.evento.cuenta
        return sensor

    # --- Entradas ---

    def recibir(self, dato: Dato, retenido: bool, ahora: int) -> list[Cambio]:
        sensor = self._sensores.setdefault(dato.sensor_id, _Sensor(dato.sensor_id))
        if retenido:
            # Llegan en cualquier orden: se juntan para aplicarlos en el correcto.
            sensor.retenidos[dato.campo] = dato.valor
            sensor.retenidos_en = ahora
        else:
            self._aplicar_retenidos(sensor, ahora)
            self._aplicar(sensor, dato.campo, dato.valor, ahora, retenido=False)
            self._notificar(sensor, ahora)
        return self._entregar()

    def revisar(self, ahora: int) -> list[Cambio]:
        """Aplica lo que depende del paso del tiempo. Se llama varias veces por segundo."""
        for sensor in self._sensores.values():
            if sensor.retenidos and ahora - sensor.retenidos_en >= AGRUPAR_RETENIDOS_MS:
                self._aplicar_retenidos(sensor, ahora)
            if (
                sensor.conectado is None
                and not sensor.retenidos
                and ahora - self._desde >= SIN_NOTICIAS_MS
            ):
                self._desconectar(sensor, ahora)
            if (
                sensor.conectado
                and sensor.movimiento is not None
                and ahora - sensor.ultima_lectura >= SIN_LECTURAS_MS
            ):
                self._cerrar(sensor, Motivo.SIN_CONEXION, ahora)
                sensor.movimiento = sensor.puntuacion = None
                self._registrar_conexion(sensor, False, ahora)
            self._notificar(sensor, ahora)
        return self._entregar()

    def broker_conectado(self, ahora: int) -> None:
        self._desde = ahora

    def broker_perdido(self, ahora: int) -> list[Cambio]:
        for sensor in self._sensores.values():
            sensor.retenidos.clear()
            self._desconectar(sensor, ahora)
            self._notificar(sensor, ahora)
        return self._entregar()

    # --- Reglas ---

    def _aplicar_retenidos(self, sensor: _Sensor, ahora: int) -> None:
        if not sensor.retenidos:
            return
        retenidos, sensor.retenidos = sensor.retenidos, {}
        for campo in Campo:
            # Una puntuación retenida es antigua: no cuenta como lectura.
            if campo in retenidos and campo is not Campo.PUNTUACION:
                self._aplicar(sensor, campo, retenidos[campo], ahora, retenido=True)
        if sensor.conectado and sensor.movimiento is None:
            self._cerrar(sensor, Motivo.RECUPERACION, ahora)
        self._notificar(sensor, ahora)

    def _aplicar(
        self, sensor: _Sensor, campo: Campo, valor: bool | float, ahora: int, retenido: bool
    ) -> None:
        if campo is Campo.CONEXION:
            if valor:
                self._conectar(sensor, ahora, retenido)
            else:
                self._desconectar(sensor, ahora)
            return
        if not sensor.conectado:
            return  # Sin conexión confirmada, sus datos no son de fiar.
        match campo:
            case Campo.CALIBRANDO:
                self._calibrar(sensor, bool(valor), ahora)
            case Campo.UMBRAL:
                sensor.umbral = valor
                if valor != sensor.umbral_publicado:
                    sensor.umbral_publicado = valor
                    self._cambios.append(UmbralCambiado(sensor.id, valor))
            case Campo.MOVIMIENTO if not sensor.calibrando:
                sensor.ultima_lectura = ahora
                sensor.comunicado = bool(valor)
                motivo = Motivo.RECUPERACION if retenido else Motivo.NORMAL
                self._mover(sensor, bool(valor), ahora, estimado=retenido, motivo=motivo)
            case Campo.PUNTUACION:
                self._leer(sensor, valor, ahora)

    def _conectar(self, sensor: _Sensor, ahora: int, retenido: bool) -> None:
        if sensor.conectado:
            return
        if not retenido:
            # Acaba de conectarse: lo que hubiera en curso se interrumpió.
            self._cerrar(sensor, Motivo.SIN_CONEXION, ahora)
        sensor.conectado = True
        sensor.ultima_lectura = ahora
        self._registrar_conexion(sensor, True, ahora)

    def _desconectar(self, sensor: _Sensor, ahora: int) -> None:
        self._cerrar(sensor, Motivo.SIN_CONEXION, ahora)
        sensor.conectado = False
        sensor.calibrando = sensor.movimiento = sensor.puntuacion = sensor.comunicado = None
        self._registrar_conexion(sensor, False, ahora)
        sensor.calibracion_registrada = None
        sensor.umbral_publicado = None  # Al volver se publica otra vez, por si cambió el broker.

    def _calibrar(self, sensor: _Sensor, empieza: bool, ahora: int) -> None:
        if empieza:
            self._cerrar(sensor, Motivo.CALIBRACION, ahora)
            sensor.movimiento = sensor.puntuacion = sensor.comunicado = None
            if not sensor.calibracion_registrada:
                self._registrar(sensor, Incidencia.CALIBRACION_INICIO, ahora)
        else:
            sensor.ultima_lectura = ahora
            if sensor.calibracion_registrada:
                self._registrar(sensor, Incidencia.CALIBRACION_FIN, ahora)
        sensor.calibrando = sensor.calibracion_registrada = empieza

    def _mover(
        self, sensor: _Sensor, hay: bool, ahora: int, estimado: bool, motivo: Motivo
    ) -> None:
        self._registrar_conexion(sensor, True, ahora)  # Por si vuelve de un corte de lecturas.
        if hay and sensor.evento is None:
            sensor.evento = _Evento(self._nuevo_id(), ahora)
            self._cambios.append(EventoAbierto(sensor.evento.id, sensor.id, ahora, estimado))
        elif not hay:
            self._cerrar(sensor, motivo, ahora)
        sensor.movimiento = hay

    def _leer(self, sensor: _Sensor, puntuacion: float, ahora: int) -> None:
        sensor.ultima_lectura = ahora
        sensor.puntuacion = puntuacion
        if sensor.movimiento is None and sensor.comunicado is not None:
            # Vuelven las lecturas tras un corte. La placa solo avisa de los cambios, así que
            # sigue valiendo lo último que dijo.
            self._mover(sensor, sensor.comunicado, ahora, estimado=True, motivo=Motivo.NORMAL)
        if sensor.evento is not None:
            sensor.evento.anotar(puntuacion)
        self._cambios.append(
            Lectura(
                sensor.id, sensor.secuencia, ahora, puntuacion, sensor.umbral, sensor.movimiento
            )
        )
        sensor.secuencia += 1
        if ahora - sensor.guardado_en >= GUARDAR_PUNTUACION_MS:
            self._guardar_estado(sensor, ahora, publicar=False)
            if sensor.evento is not None:
                evento = sensor.evento
                self._cambios.append(EventoActualizado(evento.id, evento.media, evento.maxima))

    def _cerrar(self, sensor: _Sensor, motivo: Motivo, ahora: int) -> None:
        if sensor.evento is None:
            return
        evento, sensor.evento = sensor.evento, None
        fin = max(ahora, evento.inicio)  # Por si el reloj del servidor se ha retrasado.
        self._cambios.append(
            EventoCerrado(evento.id, sensor.id, fin, motivo, evento.media, evento.maxima)
        )

    # --- Salidas ---

    def _registrar_conexion(self, sensor: _Sensor, conectado: bool, instante: int) -> None:
        """Para el histórico, estar conectado sin enviar lecturas es como no estarlo."""
        if sensor.conexion_registrada is not conectado:
            tipo = Incidencia.CONECTADO if conectado else Incidencia.DESCONECTADO
            self._registrar(sensor, tipo, instante)
        sensor.conexion_registrada = conectado

    def _registrar(self, sensor: _Sensor, tipo: Incidencia, ahora: int) -> None:
        self._cambios.append(IncidenciaRegistrada(sensor.id, tipo, ahora))

    def _notificar(self, sensor: _Sensor, ahora: int) -> None:
        actual = (sensor.conectado, sensor.calibrando, sensor.movimiento)
        if sensor.conectado is not None and actual != sensor.notificado:
            sensor.notificado = actual
            self._guardar_estado(sensor, ahora, publicar=True)

    def _guardar_estado(self, sensor: _Sensor, ahora: int, publicar: bool) -> None:
        sensor.guardado_en = ahora
        self._cambios.append(
            EstadoCambiado(
                sensor.id,
                bool(sensor.conectado),
                sensor.calibrando,
                sensor.movimiento,
                sensor.puntuacion,
                ahora,
                publicar,
            )
        )

    def _entregar(self) -> list[Cambio]:
        cambios, self._cambios = self._cambios, []
        return cambios
