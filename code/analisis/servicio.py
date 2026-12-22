"""Une las piezas: CSI interno → algoritmos → trazas."""

import logging
import queue
import threading
import time
from collections.abc import Mapping

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from pydantic import TypeAdapter, ValidationError

from analisis import VERSION
from analisis.algoritmo import Algoritmo, Resultado
from analisis.config import Config, Fabrica
from contratos import temas
from contratos.csi import Lote, LoteInvalido, decodificar
from contratos.mensajes import EstadoModulo, SaludModulo, TrazaAlgoritmo

registro = logging.getLogger("analisis")
_sensor_id = TypeAdapter(temas.SensorId)
SUSCRIPCION = f"{temas.INTERNO}/sensor/+/csi"
SALUD_S = 10
# Unos segundos de señal. Si no da tiempo a calcular, se descarta lo más antiguo.
COLA_MAXIMA = 40


def _ahora() -> int:
    return time.time_ns() // 1_000_000


class Banco:
    """Los algoritmos activos, cada uno con una copia por sensor (RES-17)."""

    def __init__(self, fabricas: Mapping[str, Fabrica]):
        self._fabricas = dict(fabricas)
        self.activos: dict[tuple[str, str], Algoritmo] = {}

    def preparar(self, sensor_id: str) -> list[tuple[str, Algoritmo]]:
        """Crea los que falten para este sensor y los devuelve."""
        nuevos = []
        for nombre, crear in list(self._fabricas.items()):
            if (nombre, sensor_id) not in self.activos:
                nuevos.append((nombre, crear()))
                self.activos[nombre, sensor_id] = nuevos[-1][1]
        return nuevos

    def recibir(
        self, sensor_id: str, lote: Lote, instante: int
    ) -> tuple[list[tuple[str, Algoritmo, Resultado]], list[tuple[str, str]]]:
        """Resultados, y algoritmo y sensor de los que se detienen por un error."""
        resultados, retirados = [], []
        for nombre in list(self._fabricas):
            algoritmo = self.activos[nombre, sensor_id]
            try:
                resultado = algoritmo.recibir(lote, instante)
            except Exception:
                # Un error detiene solo a ese algoritmo, en todos los sensores.
                registro.exception("El algoritmo %s ha fallado y se detiene", nombre)
                del self._fabricas[nombre]
                suyos = [clave for clave in self.activos if clave[0] == nombre]
                for clave in suyos:
                    del self.activos[clave]
                retirados += suyos
            else:
                if resultado is not None:
                    resultados.append((nombre, algoritmo, resultado))
        return resultados, retirados


class Servicio:
    def __init__(self, config: Config):
        self._banco = Banco(config.algoritmos)
        # None avisa de una conexión nueva.
        self._cola: queue.Queue[tuple[str, Lote, int] | None] = queue.Queue(COLA_MAXIMA)
        self._conectado = False
        self._descartados, self._avisado_en = 0, float("-inf")

        self._cliente = mqtt.Client(CallbackAPIVersion.VERSION2, client_id="analisis")
        self._cliente.username_pw_set(config.usuario, config.clave)
        self._cliente.will_set(
            temas.salud("analisis"), self._salud(EstadoModulo.CAIDO).model_dump_json(), 1, True
        )
        self._cliente.reconnect_delay_set(1, 10)
        self._cliente.on_connect = self._al_conectar
        self._cliente.on_disconnect = self._al_desconectar
        self._cliente.on_message = self._al_recibir
        self._cliente.connect_async(config.host, config.puerto, keepalive=15)

    # --- Hilo de MQTT: valida y encola ---

    def _al_conectar(self, cliente, _datos, _marcas, motivo, _propiedades) -> None:
        if motivo.is_failure:
            registro.error("El broker rechaza la conexión: %s", motivo)
            return
        registro.info("Conectado al broker")
        self._conectado = True
        self._encolar(None)
        cliente.subscribe(SUSCRIPCION)

    def _al_desconectar(self, *_) -> None:
        if self._conectado:
            self._conectado = False
            registro.warning("Se ha perdido el broker, se reintenta")

    def _al_recibir(self, _cliente, _datos, mensaje) -> None:
        try:
            sensor_id = _sensor_id.validate_python(mensaje.topic.split("/")[3])
            lote = decodificar(mensaje.payload)
        except (ValidationError, LoteInvalido):
            self._avisar_descarte("no se entiende")
        else:
            self._encolar((sensor_id, lote, _ahora()))

    def _encolar(self, elemento: tuple[str, Lote, int] | None) -> None:
        while True:
            try:
                self._cola.put_nowait(elemento)
                return
            except queue.Full:
                try:
                    antiguo = self._cola.get_nowait()
                except queue.Empty:
                    continue
                if antiguo is None:
                    elemento, antiguo = None, elemento  # El aviso de conexión no se pierde.
                self._avisar_descarte("no da tiempo a calcular")

    def _avisar_descarte(self, motivo: str) -> None:
        """Como mucho una línea por segundo."""
        self._descartados += 1
        if time.monotonic() - self._avisado_en >= 1:
            registro.warning("%d lotes descartados: %s", self._descartados, motivo)
            self._descartados, self._avisado_en = 0, time.monotonic()

    # --- Hilo principal ---

    def ejecutar(self, parar: threading.Event) -> None:
        self._cliente.loop_start()
        salud_en = time.monotonic()
        try:
            while not parar.is_set():
                try:
                    self._atender(self._cola.get(timeout=0.25))
                except queue.Empty:
                    pass
                if time.monotonic() >= salud_en and self._conectado:
                    self._publicar(
                        temas.salud("analisis"),
                        self._salud(EstadoModulo.FUNCIONA).model_dump_json(),
                    )
                    salud_en = time.monotonic() + SALUD_S
        finally:
            self._cerrar()

    def _atender(self, elemento: tuple[str, Lote, int] | None) -> None:
        if elemento is None:
            for (nombre, sensor_id), algoritmo in self._banco.activos.items():
                self._publicar_config(nombre, sensor_id, algoritmo)
            return
        sensor_id, lote, instante = elemento
        for nombre, algoritmo in self._banco.preparar(sensor_id):
            self._publicar_config(nombre, sensor_id, algoritmo)
        resultados, retirados = self._banco.recibir(sensor_id, lote, instante)
        for nombre, algoritmo, resultado in resultados:
            traza = TrazaAlgoritmo(
                version=algoritmo.config.version,
                instante=instante,
                pasos=resultado.pasos,
                conclusion=resultado.conclusion,
                desde=resultado.desde,
            )
            if self._conectado:  # Sin broker no se acumulan: ya no serían en directo.
                self._cliente.publish(
                    temas.traza_algoritmo(nombre, sensor_id), traza.model_dump_json()
                )
        self._retirar(retirados)

    def _publicar_config(self, nombre: str, sensor_id: str, algoritmo: Algoritmo) -> None:
        self._publicar(
            temas.config_algoritmo(nombre, sensor_id), algoritmo.config.model_dump_json()
        )

    def _retirar(self, claves: list[tuple[str, str]]) -> None:
        # Un valor vacío borra el retenido: el algoritmo deja de estar disponible.
        for clave in claves:
            self._publicar(temas.config_algoritmo(*clave), "")

    # --- Salida ---

    def _salud(self, estado: EstadoModulo) -> SaludModulo:
        return SaludModulo(estado=estado, version=VERSION, instante=_ahora())

    def _publicar(self, tema: str, valor: str) -> mqtt.MQTTMessageInfo | None:
        # Sin broker no se acumula nada: al volver se publica todo de nuevo.
        return self._cliente.publish(tema, valor, 1, True) if self._conectado else None

    def _cerrar(self) -> None:
        self._retirar(list(self._banco.activos))
        ultimo = self._publicar(
            temas.salud("analisis"), self._salud(EstadoModulo.CAIDO).model_dump_json()
        )
        try:
            if ultimo is not None:
                ultimo.wait_for_publish(2)
        except (RuntimeError, ValueError):
            pass  # El broker se ha ido mientras se cerraba.
        self._conectado = False
        self._cliente.disconnect()
        self._cliente.loop_stop()
