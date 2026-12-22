"""Cómo se enseña un paquete de CSI: tal como llega, sin calcular nada (RES-27)."""

from contratos.csi import Paquete


def _con_signo(csi: bytes) -> list[int]:
    return [b - 256 if b > 127 else b for b in csi]


def describir_paquete(paquete: Paquete) -> dict:
    return {
        "rssi": paquete.rssi,
        "imaginaria": _con_signo(paquete.csi[::2]),
        "real": _con_signo(paquete.csi[1::2]),
    }
