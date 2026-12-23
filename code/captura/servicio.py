"""Une las piezas: MQTT → lógica → base de datos y mensajes internos."""

import logging
import queue
import shutil
import sqlite3
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from uuid import UUID

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from captura import VERSION
from captura.config import Config as Ajustes
from captura.datos import Almacen
from captura.entrada import (
    SUSCRIPCIONES,
    Config,
    Csi,
    Entrada,
    Estado,
    Lectura,
    MensajeInvalido,
    Traza,
    interpretar,
)
from captura.logica import (
    Configs,
    Grabacion,
    OrdenRechazada,
    Pendiente,
    comprobar_espacio,
    limpiar,
    revisar_etiquetas,
    revisar_inicio,
)
from contratos import temas
from contratos.mensajes import (
    CorregirSesion,
    CrearCarpeta,
    DetenerSesion,
    EliminarCarpeta,
    EliminarSesion,
    EstadoCaptura,
    EstadoModulo,
    IniciarSesion,
    Mensaje,
    OrdenCaptura,
    OrganizarSesiones,
    RenombrarCarpeta,
    RespuestaCaptura,
    SaludModulo,
)

registro = logging.getLogger("captura")
GUARDAR_S = 1
SALUD_S = 10
ESPACIO_S = 60
SIN_GUARDAR_S = 60  # Tiempo máximo que se conserva en memoria lo que no se puede guardar.
RESPUESTAS_RECORDADAS = 100


def _ahora() -> int:
    return time.time_ns() // 1_000_000


def _libre(carpeta: Path) -> float:
    uso = shutil.disk_usage(carpeta)
    return uso.free / uso.total


class Servicio:
    def __init__(self, ajustes: Ajustes, libre: Callable[[Path], float] = _libre):
        self._carpeta = ajustes.base.parent
        self._libre = libre
        self._almacen = Almacen(ajustes.base)
        self._grabacion: Grabacion | None = None
        self._aviso: str | None = None
        if (nombre := self._almacen.interrumpir_abierta()) is not None:
            self._interrumpida(nombre, "la grabación se detuvo de forma inesperada")
        self._sin_cerrar = False  # Hay en la base una sesión abandonada, aún «en curso».
        self._fallando_desde: float | None = None
        self._conectados: dict[str, bool] = {}
        self._configs: Configs = {}
        self._respuestas: OrderedDict[UUID, RespuestaCaptura] = OrderedDict()
        # None avisa de una conexión nueva. La base solo se usa desde el hilo principal.
        self._cola: queue.SimpleQueue[tuple[Entrada | None, int]] = queue.SimpleQueue()
        self._conectado = False
        self._invalidos, self._avisado_en = 0, float("-inf")

        self._cliente = mqtt.Client(CallbackAPIVersion.VERSION2, client_id="captura")
        self._cliente.username_pw_set(ajustes.usuario, ajustes.clave)
        self._cliente.will_set(
            temas.salud("captura"), self._salud(EstadoModulo.CAIDO).model_dump_json(), 1, True
        )
        self._cliente.reconnect_delay_set(1, 10)
        self._cliente.on_connect = self._al_conectar
        self._cliente.on_disconnect = self._al_desconectar
        self._cliente.on_message = self._al_recibir
        self._cliente.connect_async(ajustes.host, ajustes.puerto, keepalive=15)

    # --- Hilo de MQTT: valida, reparte el CSI y encola ---

    def _al_conectar(self, cliente, _datos, _marcas, motivo, _propiedades) -> None:
        if motivo.is_failure:
            registro.error("El broker rechaza la conexión: %s", motivo)
            return
        registro.info("Conectado al broker")
        self._conectado = True
        self._cola.put((None, _ahora()))
        cliente.subscribe([(tema, 1) for tema in SUSCRIPCIONES])

    def _al_desconectar(self, *_) -> None:
        if self._conectado:
            self._conectado = False
            registro.warning("Se ha perdido el broker, se reintenta")

    def _al_recibir(self, cliente, _datos, mensaje) -> None:
        try:
            entrada = interpretar(mensaje.topic, mensaje.payload)
        except MensajeInvalido as error:
            self._avisar_invalido(mensaje, error)
            return
        if mensaje.retain and not isinstance(entrada, Estado | Config):
            return  # Una orden o un dato antiguos no se repiten.
        if isinstance(entrada, Csi):
            # Se reparte aquí para que grabar no lo retrase.
            cliente.publish(temas.csi_sensor(entrada.sensor_id), entrada.datos)
        self._cola.put((entrada, _ahora()))

    def _avisar_invalido(self, mensaje, error: MensajeInvalido) -> None:
        """Como mucho una línea por segundo, para que una placa averiada no llene el registro."""
        self._invalidos += 1
        if time.monotonic() - self._avisado_en >= 1:
            registro.warning(
                "%d mensajes descartados; el último, en %.100s: %s",
                self._invalidos,
                mensaje.topic,
                error,
            )
            self._invalidos, self._avisado_en = 0, time.monotonic()

    # --- Hilo principal ---

    def ejecutar(self, parar: threading.Event) -> None:
        self._cliente.loop_start()
        guardar_en = salud_en = espacio_en = time.monotonic()
        try:
            while not parar.is_set():
                self._atender(guardar_en)
                ahora = time.monotonic()
                if ahora >= guardar_en:
                    self._guardar()
                    guardar_en = ahora + GUARDAR_S
                if ahora >= espacio_en:
                    self._vigilar_espacio()
                    espacio_en = ahora + ESPACIO_S
                if ahora >= salud_en and self._conectado:
                    self._publicar(temas.salud("captura"), self._salud(EstadoModulo.FUNCIONA))
                    salud_en = ahora + SALUD_S
        finally:
            self._cerrar()

    def _atender(self, hasta: float) -> None:
        try:
            entrada, instante = self._cola.get(timeout=max(0, hasta - time.monotonic()))
        except queue.Empty:
            return
        match entrada:
            case None:
                self._publicar_estado()
            case Estado(sensor_id=sensor, estado=estado):
                self._conectados[sensor] = estado.conectado
            case Csi() | Lectura() | Config() | Traza():
                if isinstance(entrada, Config):
                    self._recordar(entrada)
                if self._grabacion is not None:
                    self._grabacion.recibir(entrada, instante)
            case _:
                self._responder(entrada, instante)

    def _recordar(self, entrada: Config) -> None:
        clave = (entrada.algoritmo, entrada.sensor_id)
        if entrada.config is None:
            self._configs.pop(clave, None)
        else:
            self._configs[clave] = entrada.config

    # --- Órdenes ---

    def _responder(self, orden: OrdenCaptura, instante: int) -> None:
        respuesta = self._respuestas.get(orden.orden_id)
        if respuesta is None:
            sobre, error = {}, None
            try:
                sobre = self._obedecer(orden, instante)
            except OrdenRechazada as rechazo:
                error = str(rechazo)
            except (sqlite3.Error, OSError) as fallo:
                registro.error("No se ha podido cumplir la orden «%s»: %s", orden.accion, fallo)
                error = "No se ha podido escribir en la base de datos"
            respuesta = RespuestaCaptura(
                orden_id=orden.orden_id, correcta=error is None, error=error, **sobre
            )
            self._respuestas[orden.orden_id] = respuesta
            if len(self._respuestas) > RESPUESTAS_RECORDADAS:
                self._respuestas.popitem(last=False)
        self._publicar(temas.CAPTURA_RESPUESTA, respuesta)
        self._publicar_estado()

    def _obedecer(self, orden: OrdenCaptura, instante: int) -> dict[str, int]:
        """Cumple la orden y devuelve sobre qué sesión o carpeta ha actuado."""
        actual = self._grabacion.sesion_id if self._grabacion is not None else None
        match orden:
            case IniciarSesion():
                return {"sesion_id": self._iniciar(orden, instante)}
            case DetenerSesion(sesion_id=sesion_id):
                if self._grabacion is None or sesion_id != actual:
                    raise OrdenRechazada("Esa sesión no se está grabando")
                self._terminar(self._grabacion, instante)
            case CorregirSesion(sesion_id=sesion_id):
                nombre, etiquetas = limpiar(orden.nombre, "El nombre"), orden.etiquetas
                self._almacen.corregir(sesion_id, nombre, orden.notas, revisar_etiquetas(etiquetas))
            case EliminarSesion(sesion_id=sesion_id):
                if sesion_id == actual:
                    raise OrdenRechazada("No se puede eliminar la sesión que se está grabando")
                self._almacen.eliminar(sesion_id)
            case CrearCarpeta(nombre=nombre):
                return {"carpeta_id": self._almacen.crear_carpeta(limpiar(nombre, "El nombre"))}
            case RenombrarCarpeta(carpeta_id=carpeta_id, nombre=nombre):
                self._almacen.renombrar_carpeta(carpeta_id, limpiar(nombre, "El nombre"))
                return {"carpeta_id": carpeta_id}
            case EliminarCarpeta(carpeta_id=carpeta_id):
                self._almacen.eliminar_carpeta(carpeta_id)
                return {"carpeta_id": carpeta_id}
            case OrganizarSesiones():
                self._almacen.organizar(orden.sesiones, orden.anadir, orden.quitar)
                return {}
        return {"sesion_id": orden.sesion_id}

    def _iniciar(self, orden: IniciarSesion, instante: int) -> int:
        if self._grabacion is not None:
            raise OrdenRechazada("Ya se está grabando una sesión")
        nombre, etiquetas = limpiar(orden.nombre, "El nombre"), revisar_etiquetas(orden.etiquetas)
        revisar_inicio(orden, {s for s, conectado in self._conectados.items() if conectado})
        comprobar_espacio(self._libre(self._carpeta))
        self._cerrar_abandonada()
        sesion_id = self._almacen.iniciar(
            nombre, orden.notas, etiquetas, orden.sensores, instante, orden.carpetas
        )
        sensores = [sensor.sensor_id for sensor in orden.sensores]
        self._grabacion = Grabacion(sesion_id, nombre, instante, sensores, self._configs)
        self._aviso, self._fallando_desde = None, None
        registro.info("Empieza la sesión %d", sesion_id)
        return sesion_id

    def _terminar(self, grabacion: Grabacion, instante: int, completa: bool = True) -> None:
        # Si falla la escritura, la sesión sigue en curso y se puede volver a detener.
        self._almacen.guardar(grabacion.sesion_id, grabacion.pendiente)
        grabacion.pendiente = Pendiente()
        self._almacen.terminar(grabacion.sesion_id, instante, completa)
        self._grabacion, self._fallando_desde = None, None
        registro.info("Termina la sesión %d", grabacion.sesion_id)

    # --- Tareas periódicas ---

    def _guardar(self) -> None:
        try:
            self._cerrar_abandonada()
            if self._grabacion is None:
                self._almacen.devolver_espacio()
                return
            if self._grabacion.pendiente:
                self._almacen.guardar(self._grabacion.sesion_id, self._grabacion.pendiente)
                self._grabacion.pendiente = Pendiente()
            if self._fallando_desde is not None:
                registro.info("La base vuelve a admitir escrituras")
                self._fallando_desde = None
        except sqlite3.Error as error:
            self._no_se_puede_guardar(error)
        self._publicar_estado()

    def _no_se_puede_guardar(self, error: sqlite3.Error) -> None:
        ahora = time.monotonic()
        if self._fallando_desde is None:
            registro.error("No se puede escribir en la base, se reintenta: %s", error)
            self._fallando_desde = ahora
        elif self._grabacion is not None and ahora - self._fallando_desde > SIN_GUARDAR_S:
            self._abandonar(self._grabacion, "no se puede escribir en la base de datos")

    def _abandonar(self, grabacion: Grabacion, motivo: str) -> None:
        """Deja de grabar aunque la base no responda: ya se marcará cuando vuelva."""
        self._interrumpida(grabacion.nombre, motivo)
        self._grabacion, self._sin_cerrar = None, True

    def _cerrar_abandonada(self) -> None:
        if self._sin_cerrar:
            self._almacen.interrumpir_abierta()
            self._sin_cerrar, self._fallando_desde = False, None

    def _interrumpida(self, sesion: str, motivo: str) -> None:
        self._aviso = f"Se ha interrumpido la sesión «{sesion}»: {motivo}"
        registro.warning(self._aviso)

    def _vigilar_espacio(self) -> None:
        if self._grabacion is None:
            return
        try:
            comprobar_espacio(self._libre(self._carpeta))
        except OrdenRechazada as motivo:
            self._interrumpir(str(motivo))
            self._publicar_estado()

    def _interrumpir(self, motivo: str) -> None:
        if (grabacion := self._grabacion) is None:
            return
        try:
            self._terminar(grabacion, _ahora(), completa=False)
        except sqlite3.Error:
            self._abandonar(grabacion, motivo)
        else:
            self._interrumpida(grabacion.nombre, motivo)

    # --- Salida ---

    def _publicar_estado(self) -> None:
        estado = self._grabacion.estado() if self._grabacion is not None else EstadoCaptura()
        self._publicar(
            temas.CAPTURA_ESTADO, estado.model_copy(update={"aviso": self._aviso}), retenido=True
        )

    def _salud(self, estado: EstadoModulo) -> SaludModulo:
        return SaludModulo(estado=estado, version=VERSION, instante=_ahora())

    def _publicar(self, tema: str, mensaje: Mensaje, retenido: bool | None = None):
        if retenido is None:
            retenido = isinstance(mensaje, SaludModulo)
        # Sin broker no se acumula nada: al volver se publica el estado del momento.
        if self._conectado:
            return self._cliente.publish(tema, mensaje.model_dump_json(), 1, retenido)
        return None

    def _cerrar(self) -> None:
        self._interrumpir("la grabación se ha parado")
        if self._conectado:
            self._publicar_estado()
            ultimo = self._publicar(temas.salud("captura"), self._salud(EstadoModulo.CAIDO))
            try:
                if ultimo is not None:
                    ultimo.wait_for_publish(2)
            except (RuntimeError, ValueError):
                pass  # El broker se ha ido mientras se cerraba.
        self._conectado = False
        self._cliente.disconnect()
        self._cliente.loop_stop()
        self._almacen.cerrar()
