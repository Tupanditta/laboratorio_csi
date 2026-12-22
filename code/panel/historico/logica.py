"""Sitúa cada movimiento y cada hueco en la habitación donde estaba el sensor (CU-04)."""

import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace

from panel.comun.eventos import Valor, valor_actual
from panel.historico.datos import (
    Archivo,
    Asignacion,
    Evento,
    Habitacion,
    Incidencia,
    Posicion,
    Situacion,
)

DIA_MS = 24 * 3600 * 1000
POR_PAGINA = 500
MAX_HUECOS = 1000


class PeriodoNoValido(Exception):
    pass


@dataclass(frozen=True)
class Movimiento:
    id: str
    habitacion_id: int | None  # None: el sensor no estaba en ninguna
    sensor_id: str
    inicio: int
    estimado: bool
    fin: int | None
    motivo_cierre: str | None
    en_curso: bool  # Falso y sin fin: se perdió la pista y no se sabe cuándo terminó


@dataclass(frozen=True)
class Hueco:
    habitacion_id: int
    sensor_id: str
    tipo: Valor  # `sin_datos` o `calibrando`
    inicio: int
    fin: int | None  # None: continúa


@dataclass(frozen=True)
class Filtro:
    """Sin habitación, todas. Con `sin_asignar`, los de sensores que no estaban en ninguna."""

    desde: int | None = None
    hasta: int | None = None
    habitacion_id: int | None = None
    sin_asignar: bool = False


def _ahora() -> int:
    return time.time_ns() // 1_000_000


class _Lugares:
    """En qué habitación estaba cada sensor en cada momento."""

    def __init__(self, asignaciones: list[Asignacion]):
        self._de: dict[str, list[Asignacion]] = {}
        for asignacion in asignaciones:
            self._de.setdefault(asignacion.sensor_id, []).append(asignacion)

    def de(self, sensor_id: str) -> list[Asignacion]:
        return self._de.get(sensor_id, [])

    def habitacion(self, sensor_id: str, instante: int) -> int | None:
        for a in self.de(sensor_id):
            if a.desde <= instante and (a.hasta is None or instante < a.hasta):
                return a.habitacion_id
        return None


class Historico:
    def __init__(self, archivo: Archivo, hora: Callable[[], int] = _ahora):
        self._archivo, self._hora = archivo, hora

    def habitaciones(self) -> list[Habitacion]:
        return self._archivo.habitaciones()

    def completar(self, filtro: Filtro) -> Filtro:
        """Con el periodo por defecto, las últimas 24 h, si falta alguno de los límites."""
        hasta = self._hora() + 1 if filtro.hasta is None else filtro.hasta
        desde = max(0, hasta - DIA_MS) if filtro.desde is None else filtro.desde
        if desde >= hasta:
            raise PeriodoNoValido("El inicio debe ser anterior al fin")
        return replace(filtro, desde=desde, hasta=hasta)

    def movimientos(
        self, filtro: Filtro, tras: Posicion | None = None, maximo: int = POR_PAGINA
    ) -> tuple[list[Movimiento], Posicion | None]:
        """Una página, y desde dónde seguir si hay más."""
        ahora, filtro = self._hora(), self.completar(filtro)
        lugares = _Lugares(self._archivo.asignaciones()[0])
        pagina: list[Movimiento] = []
        with self._archivo.eventos() as eventos:
            situaciones = eventos.situaciones()
            for evento in eventos.movimientos(filtro.desde, filtro.hasta, tras):
                habitacion = lugares.habitacion(evento.sensor_id, evento.inicio)
                if filtro.sin_asignar and habitacion is not None:
                    continue
                if filtro.habitacion_id is not None and habitacion != filtro.habitacion_id:
                    continue
                if len(pagina) == maximo:
                    return pagina, Posicion(pagina[-1].inicio, pagina[-1].id)
                en_curso = _en_curso(evento, situaciones.get(evento.sensor_id), ahora)
                pagina.append(
                    Movimiento(
                        evento.id, habitacion, evento.sensor_id, evento.inicio, evento.estimado,
                        evento.fin, evento.motivo_cierre, en_curso,
                    )
                )  # fmt: skip
        return pagina, None

    def huecos(self, filtro: Filtro) -> tuple[list[Hueco], bool]:
        """Los más recientes, y si se han dejado fuera otros por ser demasiados."""
        ahora, filtro = self._hora(), self.completar(filtro)
        asignaciones, deteccion = self._archivo.asignaciones()
        lugares = _Lugares(asignaciones)
        huecos: list[Hueco] = []
        with self._archivo.eventos() as eventos:
            for sensor, situacion in eventos.situaciones().items():
                if sensor not in deteccion:
                    continue
                incidencias = eventos.incidencias(sensor, filtro.desde, filtro.hasta)
                if (perdido := _pista_perdida(situacion, ahora)) is not None:
                    incidencias.append(perdido)
                for tipo, inicio, fin in _intervalos(incidencias):
                    huecos += _repartir(lugares.de(sensor), sensor, tipo, inicio, fin)
        huecos = [
            h
            for h in huecos
            if h.inicio < filtro.hasta
            and (h.fin is None or h.fin > filtro.desde)
            and filtro.habitacion_id in (None, h.habitacion_id)
        ]
        huecos.sort(key=lambda h: (h.inicio, h.sensor_id), reverse=True)
        return huecos[:MAX_HUECOS], len(huecos) > MAX_HUECOS


def _en_curso(evento: Evento, situacion: Situacion | None, ahora: int) -> bool:
    return (
        evento.fin is None
        and situacion is not None
        and valor_actual(*situacion, ahora) is Valor.MOVIMIENTO
    )


def _pista_perdida(situacion: Situacion, ahora: int) -> Incidencia | None:
    """Consta como conectado, pero no hay datos: no llegan o `ingesta` está parada."""
    if situacion.conectado and valor_actual(*situacion, ahora) is Valor.SIN_DATOS:
        return Incidencia("desconectado", situacion.actualizado_en)
    return None


_EMPIEZA = {"desconectado": Valor.SIN_DATOS, "calibracion_inicio": Valor.CALIBRANDO}


def _intervalos(incidencias: list[Incidencia]) -> Iterator[tuple[Valor, int, int | None]]:
    """Tramos entre incidencias en los que no se sabía si había movimiento."""
    tipo, inicio = None, 0
    for incidencia in incidencias:
        nuevo = _EMPIEZA.get(incidencia.tipo)
        if nuevo is tipo:
            continue
        if tipo is not None and incidencia.instante > inicio:
            yield tipo, inicio, incidencia.instante
        tipo, inicio = nuevo, incidencia.instante
    if tipo is not None:
        yield tipo, inicio, None


def _repartir(
    asignaciones: list[Asignacion], sensor: str, tipo: Valor, inicio: int, fin: int | None
) -> Iterator[Hueco]:
    """Un sensor puede cambiar de habitación, o quedarse sin ella, durante un hueco."""
    for a in asignaciones:
        principio = max(inicio, a.desde)
        final = min((f for f in (fin, a.hasta) if f is not None), default=None)
        if final is None or principio < final:
            yield Hueco(a.habitacion_id, sensor, tipo, principio, final)
