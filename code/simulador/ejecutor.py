"""Ejecuta un escenario contra el broker, respetando los tiempos."""

import heapq
import time
from collections.abc import Callable
from itertools import takewhile

from contratos import temas
from simulador.conexion import Conexion, ErrorDeBroker, Salud, conectar_placa, despedir_placa
from simulador.config import Config
from simulador.escenarios import Accion, Tipo, generar

PAUSA_MAXIMA_S = 0.5  # Para revisar la salud y el broker aunque no haya nada que publicar.


def _describir(accion: Accion) -> str | None:
    """Texto para la consola. Las puntuaciones y el CSI se omiten: llegan cuatro por segundo."""
    match accion.tipo:
        case Tipo.CONECTAR:
            return "se conecta"
        case Tipo.DESPEDIRSE:
            return "se apaga de forma ordenada"
        case Tipo.ENMUDECER:
            return "se queda sin corriente"
    if not accion.valido:
        return f"envía un mensaje inválido: {accion.valor[:20]!r}"
    return {
        (temas.MOTION, b"ON"): "empieza el movimiento",
        (temas.MOTION, b"OFF"): "sin movimiento",
        (temas.CALIBRATING, b"ON"): "empieza a calibrar",
        (temas.CALIBRATING, b"OFF"): "termina de calibrar",
    }.get((accion.tema.split("/", 3)[-1], accion.valor))


def ejecutar(
    config: Config,
    escenario: str,
    sensores: list[str],
    semilla: int,
    duracion_s: float | None,
    velocidad: float = 1,
    mostrar: Callable[[str], None] = print,
) -> None:
    """Simula hasta agotar la duración. Sin duración, hasta que se interrumpa."""
    # `merge` conserva el orden de cada sensor cuando varias acciones coinciden en el tiempo.
    acciones = heapq.merge(*(generar(escenario, s, semilla) for s in sensores), key=lambda a: a.ms)
    if duracion_s is not None:
        acciones = takewhile(lambda a: a.ms <= duracion_s * 1000, acciones)

    placas: dict[str, Conexion] = {}
    mudas: list[Conexion] = []  # Se conservan para que su conexión siga abierta.
    salud = Salud(config)
    inicio = time.monotonic()

    def esperar_hasta(ms: float) -> None:
        while True:
            salud.avisar()
            if salud.perdida or any(placa.perdida for placa in placas.values()):
                raise ErrorDeBroker("Se ha perdido la conexión con el broker")
            falta = inicio + ms / 1000 / velocidad - time.monotonic()
            if falta <= 0:
                return
            time.sleep(min(falta, PAUSA_MAXIMA_S))

    try:
        for accion in acciones:
            esperar_hasta(accion.ms)
            match accion.tipo:
                case Tipo.CONECTAR:
                    placas[accion.sensor_id] = conectar_placa(config, accion.sensor_id)
                case Tipo.PUBLICAR:
                    placas[accion.sensor_id].publicar(accion.tema, accion.valor, accion.retenido)
                case Tipo.DESPEDIRSE:
                    despedir_placa(placas.pop(accion.sensor_id), accion.sensor_id)
                case Tipo.ENMUDECER:
                    muda = placas.pop(accion.sensor_id)
                    muda.enmudecer()
                    mudas.append(muda)
            if texto := _describir(accion):
                mostrar(f"{accion.ms / 1000:7.1f} s  {accion.sensor_id}  {texto}")
        if duracion_s is not None:
            esperar_hasta(duracion_s * 1000)
    finally:
        for sensor_id, placa in placas.items():
            despedir_placa(placa, sensor_id)
        salud.cerrar()
