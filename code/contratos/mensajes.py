"""Contenido de los mensajes internos `lab/v1/` (design.md, sección 4.3).

Los campos desconocidos se ignoran, para poder añadir campos opcionales sin
cambiar de versión. Los instantes son milisegundos en UTC.
"""

from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from contratos.temas import SensorId

Instante = Annotated[int, Field(ge=0, strict=True)]
Puntuacion = Annotated[float, Field(ge=0, le=1, strict=True)]
Booleano = Annotated[bool, Field(strict=True)]


class Mensaje(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class EstadoSensor(Mensaje):
    """Último estado conocido. En `calibrando` y `movimiento`, None es «desconocido»."""

    conectado: Booleano
    calibrando: Booleano | None
    movimiento: Booleano | None
    instante: Instante


class LecturaSensor(Mensaje):
    secuencia: Annotated[int, Field(ge=0, strict=True)]
    instante: Instante
    puntuacion: Puntuacion | None
    umbral: Puntuacion | None
    movimiento: Booleano | None


class TipoEvento(StrEnum):
    INICIO = "inicio"
    FIN = "fin"


class EventoMovimiento(Mensaje):
    evento_id: UUID
    tipo: TipoEvento
    instante: Instante
    puntuacion_media: Puntuacion | None = None
    puntuacion_max: Puntuacion | None = None


# Más antiguo, el módulo se da por caído: quizá esté bloqueado (design.md, sección 4.3).
SALUD_CADUCA_MS = 30_000


class EstadoModulo(StrEnum):
    FUNCIONA = "funciona"
    CAIDO = "caido"


class SaludModulo(Mensaje):
    """`caido` es el testamento MQTT: su instante es el de la conexión, no el de la caída."""

    estado: EstadoModulo
    version: Annotated[str, Field(min_length=1)]
    instante: Instante


# --- Algoritmos ---

Numero = Annotated[float, Field(allow_inf_nan=False)]
Valor = bool | int | Numero | str | None
Version = Annotated[str, Field(min_length=1, max_length=40)]


class PasoAlgoritmo(Mensaje):
    nombre: str
    explicacion: str


class ConfigAlgoritmo(Mensaje):
    version: Version
    parametros: dict[str, Valor]
    pasos: tuple[PasoAlgoritmo, ...]


class ValorPaso(Mensaje):
    """Resultado intermedio: un valor, o uno por subportadora."""

    nombre: str
    valor: Valor | tuple[Numero | None, ...]


class TrazaAlgoritmo(Mensaje):
    version: Version
    instante: Instante
    pasos: tuple[ValorPaso, ...]
    conclusion: Annotated[str, Field(min_length=1)]
    desde: Instante | None = None  # Cuándo empezó a ser cierta la conclusión


# --- Grabación de sesiones ---

SesionId = Annotated[int, Field(ge=1, lt=2**63, strict=True)]
NombreSesion = Annotated[str, Field(min_length=1, max_length=80)]
Notas = Annotated[str, Field(max_length=2000)]
CarpetaId = SesionId
NombreCarpeta = Annotated[str, Field(min_length=1, max_length=60)]
Carpetas = Annotated[tuple[CarpetaId, ...], Field(max_length=100)]


class Antena(StrEnum):
    INTEGRADA = "integrada"
    EXTERNA = "externa"


class Modo(StrEnum):
    ROUTER = "router"
    PLACA_PLACA = "placa_placa"


class TipoEtiqueta(StrEnum):
    SITUACION = "situacion"
    CONFIGURACION = "configuracion"


class Etiqueta(Mensaje):
    nombre: Annotated[str, Field(min_length=1, max_length=60)]
    tipo: TipoEtiqueta


class SensorSesion(Mensaje):
    sensor_id: SensorId
    habitacion: str | None
    antena: Antena
    modo: Modo
    distancia_m: Annotated[float, Field(gt=0, le=100)] | None = None


class IniciarSesion(Mensaje):
    accion: Literal["iniciar"] = "iniciar"
    orden_id: UUID
    nombre: NombreSesion
    notas: Notas | None = None
    etiquetas: Annotated[tuple[Etiqueta, ...], Field(max_length=20)]
    sensores: Annotated[tuple[SensorSesion, ...], Field(min_length=1, max_length=20)]
    carpetas: Carpetas = ()


class DetenerSesion(Mensaje):
    accion: Literal["detener"] = "detener"
    orden_id: UUID
    sesion_id: SesionId


class CorregirSesion(Mensaje):
    """Sustituye los datos descriptivos. Los grabados no se pueden cambiar (CU-09)."""

    accion: Literal["corregir"] = "corregir"
    orden_id: UUID
    sesion_id: SesionId
    nombre: NombreSesion
    notas: Notas | None
    etiquetas: Annotated[tuple[Etiqueta, ...], Field(max_length=20)]


class EliminarSesion(Mensaje):
    accion: Literal["eliminar"] = "eliminar"
    orden_id: UUID
    sesion_id: SesionId


class CrearCarpeta(Mensaje):
    accion: Literal["crear_carpeta"] = "crear_carpeta"
    orden_id: UUID
    nombre: NombreCarpeta


class RenombrarCarpeta(Mensaje):
    accion: Literal["renombrar_carpeta"] = "renombrar_carpeta"
    orden_id: UUID
    carpeta_id: CarpetaId
    nombre: NombreCarpeta


class EliminarCarpeta(Mensaje):
    """Las sesiones que contiene se conservan."""

    accion: Literal["eliminar_carpeta"] = "eliminar_carpeta"
    orden_id: UUID
    carpeta_id: CarpetaId


class OrganizarSesiones(Mensaje):
    """Solo dice qué cambia: dos ventanas del panel no se deshacen los cambios una a otra."""

    accion: Literal["organizar"] = "organizar"
    orden_id: UUID
    sesiones: Annotated[tuple[SesionId, ...], Field(min_length=1, max_length=1000)]
    anadir: Carpetas = ()
    quitar: Carpetas = ()


OrdenCaptura = (
    IniciarSesion
    | DetenerSesion
    | CorregirSesion
    | EliminarSesion
    | CrearCarpeta
    | RenombrarCarpeta
    | EliminarCarpeta
    | OrganizarSesiones
)
orden_captura: TypeAdapter[OrdenCaptura] = TypeAdapter(
    Annotated[OrdenCaptura, Field(discriminator="accion")]
)


class RespuestaCaptura(Mensaje):
    orden_id: UUID
    correcta: Booleano
    error: str | None = None
    sesion_id: SesionId | None = None
    carpeta_id: CarpetaId | None = None


class Recuento(Mensaje):
    recibidos: Annotated[int, Field(ge=0)] = 0
    perdidos: Annotated[int, Field(ge=0)] = 0


class EstadoCaptura(Mensaje):
    """`sesion_id` nulo: no se está grabando. Los recuentos son de la sesión en curso."""

    sesion_id: SesionId | None = None
    inicio: Instante | None = None
    lecturas: Recuento = Recuento()
    csi: Recuento = Recuento()
    resultados: Annotated[int, Field(ge=0)] = 0
    aviso: str | None = None  # Por qué se interrumpió la última sesión
