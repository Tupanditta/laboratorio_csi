"""Reglas para gestionar habitaciones, sensores y asignaciones."""

import logging
import time
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from pydantic import TypeAdapter, ValidationError

from contratos.temas import SensorId
from panel.configuracion.datos import (
    Almacen,
    Antena,
    EventosNoDisponibles,
    Habitacion,
    Operaciones,
    Sensor,
    SensoresVistos,
    SensorVisto,
    Uso,
)

registro = logging.getLogger("panel")
LONGITUD_NOMBRE = 60
_sensor_id = TypeAdapter(SensorId)


class DatoNoValido(ValueError):
    pass


class NoExiste(Exception):
    pass


class Conflicto(Exception):
    """El cambio no es compatible con lo que ya hay guardado."""


class YaAsignado(Conflicto):
    """El sensor está en otra habitación: hay que confirmar el traslado (CU-05, A3)."""

    def __init__(self, habitacion: Habitacion):
        super().__init__(f"El sensor ya está en «{habitacion.nombre}»")
        self.habitacion = habitacion


@dataclass(frozen=True)
class Resumen:
    habitaciones: list[Habitacion]
    sensores: list[Sensor]
    no_registrados: list[SensorVisto] | None  # None: no se ha podido averiguar


def _ahora() -> int:
    return time.time_ns() // 1_000_000


def _limpiar(nombre: str) -> str:
    nombre = " ".join(unicodedata.normalize("NFC", nombre).split())
    if not 1 <= len(nombre) <= LONGITUD_NOMBRE or not nombre.isprintable():
        raise DatoNoValido(f"El nombre debe tener entre 1 y {LONGITUD_NOMBRE} caracteres visibles")
    return nombre


def _comprobar_libre(op: Operaciones, nombre: str, propia: int | None = None) -> None:
    for otra in op.habitaciones():
        # «Salón» y «salón» serían la misma habitación para quien las lee.
        if otra.id != propia and otra.nombre.casefold() == nombre.casefold():
            aviso = "" if otra.activa else ", aunque está desactivada"
            raise Conflicto(f"Ya existe una habitación con el nombre «{otra.nombre}»{aviso}")


def _buscar[T: (Habitacion, Sensor)](elementos: Iterable[T], identificador, que: str) -> T:
    for elemento in elementos:
        if elemento.id == identificador:
            return elemento
    raise NoExiste(f"No existe {que}")


def _habitacion(op: Operaciones, identificador: int) -> Habitacion:
    return _buscar(op.habitaciones(), identificador, "esa habitación")


def _sensor(op: Operaciones, identificador: str) -> Sensor:
    return _buscar(op.sensores(), identificador, "ese sensor")


class Casa:
    def __init__(self, almacen: Almacen, vistos: SensoresVistos, hora: Callable[[], int] = _ahora):
        self._almacen = almacen
        self._vistos = vistos
        self._hora = hora

    def resumen(self) -> Resumen:
        try:
            vistos = self._vistos.leer()
        except EventosNoDisponibles as error:
            registro.warning("No se pueden mostrar los sensores no registrados: %s", error)
            vistos = None
        with self._almacen.leer() as op:
            habitaciones, sensores = op.habitaciones(), op.sensores()
        if vistos is not None:
            registrados = {sensor.id for sensor in sensores}
            vistos = [visto for visto in vistos if visto.id not in registrados]
        return Resumen(habitaciones, sensores, vistos)

    # --- Habitaciones ---

    def crear_habitacion(self, nombre: str) -> Habitacion:
        nombre = _limpiar(nombre)
        with self._almacen.cambiar() as op:
            _comprobar_libre(op, nombre)
            return Habitacion(op.crear_habitacion(nombre), nombre, True)

    def cambiar_habitacion(
        self, identificador: int, nombre: str | None = None, activa: bool | None = None
    ) -> Habitacion:
        """Al desactivarla, sus sensores quedan sin habitación."""
        with self._almacen.cambiar() as op:
            habitacion = _habitacion(op, identificador)
            if nombre is not None:
                nombre = _limpiar(nombre)
                _comprobar_libre(op, nombre, identificador)
                habitacion = replace(habitacion, nombre=nombre)
            if activa is not None:
                habitacion = replace(habitacion, activa=activa)
            op.guardar_habitacion(habitacion)
            if not habitacion.activa:
                for sensor in op.sensores():
                    if sensor.habitacion_id == identificador:
                        op.cerrar_asignacion(sensor.id, self._instante(op, sensor.id))
            return habitacion

    # --- Sensores ---

    def registrar_sensor(self, identificador: str, nombre: str, uso: Uso, antena: Antena) -> Sensor:
        try:
            _sensor_id.validate_python(identificador)
        except ValidationError:
            raise DatoNoValido(
                "El identificador admite hasta 32 letras minúsculas sin tildes, números y guiones, "
                "y no puede empezar por un guion"
            ) from None
        sensor = Sensor(identificador, _limpiar(nombre), uso, antena, True, None)
        with self._almacen.cambiar() as op:
            for otro in op.sensores():
                if otro.id == identificador:
                    aviso = "" if otro.activo else ", aunque está desactivado"
                    raise Conflicto(
                        f"Ya existe un sensor con el identificador «{identificador}»{aviso}"
                    )
            op.crear_sensor(sensor, self._hora())
        return sensor

    def cambiar_sensor(
        self,
        identificador: str,
        nombre: str | None = None,
        uso: Uso | None = None,
        antena: Antena | None = None,
        activo: bool | None = None,
    ) -> Sensor:
        """Al desactivarlo, queda sin habitación."""
        with self._almacen.cambiar() as op:
            sensor = _sensor(op, identificador)
            nuevos = {"nombre": nombre, "uso": uso, "antena": antena, "activo": activo}
            if nombre is not None:
                nuevos["nombre"] = _limpiar(nombre)
            sensor = replace(sensor, **{c: v for c, v in nuevos.items() if v is not None})
            op.guardar_sensor(sensor)
            if not sensor.activo and sensor.habitacion_id is not None:
                op.cerrar_asignacion(identificador, self._instante(op, identificador))
                sensor = replace(sensor, habitacion_id=None)
            return sensor

    def asignar(self, sensor_id: str, habitacion_id: int, trasladar: bool = False) -> Sensor:
        """Repetirlo no cambia nada. Para moverlo de habitación hace falta `trasladar`."""
        with self._almacen.cambiar() as op:
            sensor = _sensor(op, sensor_id)
            habitacion = _habitacion(op, habitacion_id)
            if not sensor.activo:
                raise Conflicto("El sensor está desactivado")
            if not habitacion.activa:
                raise Conflicto("La habitación está desactivada")
            if sensor.habitacion_id == habitacion_id:
                return sensor
            instante = self._instante(op, sensor_id)
            if sensor.habitacion_id is not None:
                if not trasladar:
                    raise YaAsignado(_habitacion(op, sensor.habitacion_id))
                op.cerrar_asignacion(sensor_id, instante)
            op.abrir_asignacion(sensor_id, habitacion_id, instante)
            return replace(sensor, habitacion_id=habitacion_id)

    def _instante(self, op: Operaciones, sensor_id: str) -> int:
        """La hora actual, pero siempre posterior a su último cambio.

        Si el reloj del servidor se atrasa, dos asignaciones no pueden solaparse.
        """
        ultimo = op.ultimo_cambio(sensor_id)
        return self._hora() if ultimo is None else max(self._hora(), ultimo + 1)
