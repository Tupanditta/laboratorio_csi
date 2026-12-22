"""Lo último que se sabe de cada sensor, para enviarlo a los navegadores.

Se guardan solo los datos más recientes. Un navegador lento se salta los antiguos y
nunca frena a los demás ni a quien publica (design.md, sección 10.2).
"""

import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from contratos.csi import Lote
from contratos.mensajes import ConfigAlgoritmo, EstadoSensor, LecturaSensor, TrazaAlgoritmo
from panel.laboratorio.datos import Mensaje

RECORDADOS = 120  # Unos 10 s de un sensor con lecturas, CSI y un algoritmo


def _ahora() -> int:
    return time.time_ns() // 1_000_000


@dataclass
class _Sensor:
    estado: dict | None = None
    configs: dict[str, dict] = field(default_factory=dict)
    version: int = 0  # Sube cuando cambia el estado o una configuración.
    # Cuándo llegó lo último de cada etapa, para saber cuál se ha parado (CU-15, A4).
    ultimos: dict[str, int] = field(default_factory=dict)
    datos: deque[tuple[int, str, dict]] = field(default_factory=lambda: deque(maxlen=RECORDADOS))


def _con_signo(csi: bytes) -> list[int]:
    return [b - 256 if b > 127 else b for b in csi]


def _describir_lote(lote: Lote, ahora: int) -> dict:
    """El lote con la señal de su último paquete, tal como llega: sin calcular nada."""
    ultimo = lote.paquetes[-1]
    return {
        "secuencia": lote.secuencia,
        "instante": ahora,
        "paquetes": len(lote.paquetes),
        "rssi": ultimo.rssi,
        "imaginaria": _con_signo(ultimo.csi[::2]),
        "real": _con_signo(ultimo.csi[1::2]),
    }


class Vivo:
    def __init__(self, hora: Callable[[], int] = _ahora):
        self._hora = hora
        self._sensores: dict[str, _Sensor] = {}
        self._numero = 0
        self._cerrojo = threading.Lock()

    def recibir(self, mensaje: Mensaje) -> None:
        ahora = self._hora()
        with self._cerrojo:
            sensor = self._sensores.setdefault(mensaje.sensor_id, _Sensor())
            match mensaje.contenido:
                case EstadoSensor() as estado:
                    sensor.estado = estado.model_dump(mode="json")
                    sensor.version += 1
                case ConfigAlgoritmo() as config:
                    sensor.configs[mensaje.algoritmo] = config.model_dump(mode="json")
                    sensor.version += 1
                case None:
                    sensor.configs.pop(mensaje.algoritmo, None)
                    sensor.version += 1
                case LecturaSensor() as lectura:
                    self._anotar(sensor, "lectura", lectura.model_dump(mode="json"), ahora)
                case Lote() as lote:
                    self._anotar(sensor, "csi", _describir_lote(lote, ahora), ahora)
                case TrazaAlgoritmo() as traza:
                    datos = {"algoritmo": mensaje.algoritmo} | traza.model_dump(mode="json")
                    self._anotar(sensor, "traza", datos, ahora)

    def _anotar(self, sensor: _Sensor, tipo: str, datos: dict, ahora: int) -> None:
        self._numero += 1
        sensor.datos.append((self._numero, tipo, datos))
        etapa = f"traza:{datos['algoritmo']}" if tipo == "traza" else tipo
        sensor.ultimos[etapa] = ahora

    @property
    def numero(self) -> int:
        """Posición del último dato: quien empieza a mirar recibe lo que venga después."""
        with self._cerrojo:
            return self._numero

    def sensores(self) -> list[dict]:
        with self._cerrojo:
            return [
                {"id": sensor_id} | self._ficha(sensor)
                for sensor_id, sensor in sorted(self._sensores.items())
            ]

    @staticmethod
    def _ficha(sensor: _Sensor) -> dict:
        return {"estado": sensor.estado, "algoritmos": dict(sensor.configs)}

    def ficha(self, sensor_id: str) -> tuple[int, dict]:
        """Estado y algoritmos, con un número que cambia cuando cambian."""
        with self._cerrojo:
            sensor = self._sensores.get(sensor_id) or _Sensor()
            return sensor.version, self._ficha(sensor)

    def desde(self, sensor_id: str, numero: int) -> tuple[int, dict]:
        """Los datos posteriores a `numero` y la posición desde la que seguir."""
        with self._cerrojo:
            sensor = self._sensores.get(sensor_id) or _Sensor()
            nuevos = [dato for dato in sensor.datos if dato[0] > numero]
            resultado = {
                "hora": self._hora(),
                "ultimos": dict(sensor.ultimos),
                "lecturas": [d for _, tipo, d in nuevos if tipo == "lectura"],
                "csi": [d for _, tipo, d in nuevos if tipo == "csi"],
                "trazas": [d for _, tipo, d in nuevos if tipo == "traza"],
            }
            return (nuevos[-1][0] if nuevos else numero), resultado
