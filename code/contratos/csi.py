"""Formato binario de un lote de CSI (design.md, sección 4.4).

Es provisional (`FORMATO = 0`): el definitivo depende de lo que entregue la placa real.
Todos los números van en orden *little-endian*, el de la placa:

    lote     formato u8 | secuencia u32 | paquetes u16 | subportadoras u16
    paquete  instante u32 | rssi i8 | por subportadora: imaginaria i8, real i8
"""

import struct
from dataclasses import dataclass

FORMATO = 0
MAX_PAQUETES = 1000
MAX_SUBPORTADORAS = 256
_LOTE = struct.Struct("<BIHH")
_PAQUETE = struct.Struct("<Ib")


class LoteInvalido(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Paquete:
    instante_us: int  # Reloj de la placa desde que arrancó; vuelve a 0 cada 71 minutos.
    rssi: int  # dBm
    csi: bytes  # Dos bytes por subportadora: parte imaginaria y parte real, con signo.


@dataclass(frozen=True, slots=True)
class Lote:
    secuencia: int  # Sube de uno en uno y vuelve a 0 cuando la placa se reinicia.
    subportadoras: int
    paquetes: tuple[Paquete, ...]


def codificar(lote: Lote) -> bytes:
    partes = [_LOTE.pack(FORMATO, lote.secuencia, len(lote.paquetes), lote.subportadoras)]
    for paquete in lote.paquetes:
        if len(paquete.csi) != 2 * lote.subportadoras:
            raise ValueError("El paquete no tiene dos bytes por subportadora")
        partes += (_PAQUETE.pack(paquete.instante_us, paquete.rssi), paquete.csi)
    return b"".join(partes)


def decodificar(datos: bytes) -> Lote:
    if len(datos) < _LOTE.size:
        raise LoteInvalido("cabecera incompleta")
    formato, secuencia, cuantos, subportadoras = _LOTE.unpack_from(datos)
    if formato != FORMATO:
        raise LoteInvalido(f"formato {formato} desconocido")
    if not 1 <= cuantos <= MAX_PAQUETES or not 1 <= subportadoras <= MAX_SUBPORTADORAS:
        raise LoteInvalido("número de paquetes o de subportadoras fuera de límites")
    ancho = _PAQUETE.size + 2 * subportadoras
    if len(datos) != _LOTE.size + cuantos * ancho:
        raise LoteInvalido("el tamaño no coincide con la cabecera")
    paquetes = []
    for inicio in range(_LOTE.size, len(datos), ancho):
        instante, rssi = _PAQUETE.unpack_from(datos, inicio)
        csi = bytes(datos[inicio + _PAQUETE.size : inicio + ancho])
        paquetes.append(Paquete(instante, rssi, csi))
    return Lote(secuencia, subportadoras, tuple(paquetes))
