import pytest

from contratos.csi import Lote, LoteInvalido, Paquete, codificar, decodificar

LOTE = Lote(7, 2, (Paquete(1000, -50, b"\x01\xff\x02\x80"), Paquete(2**32 - 1, -90, bytes(4))))
BYTES = bytes.fromhex("00 07000000 0200 0200  e8030000 ce 01ff0280  ffffffff a6 00000000")


def test_formato_exacto():
    """Fija los bytes: si cambian, hace falta un número de formato nuevo."""
    assert codificar(LOTE) == BYTES
    assert decodificar(BYTES) == LOTE


@pytest.mark.parametrize("cortado", range(len(BYTES)))
def test_lote_incompleto(cortado):
    with pytest.raises(LoteInvalido):
        decodificar(BYTES[:cortado])


@pytest.mark.parametrize(
    "malo",
    [
        BYTES + b"\x00",
        b"\x01" + BYTES[1:],
        bytes(9),
        bytes.fromhex("00 00000000 0100 0000 00000000 00"),  # Sin subportadoras
        b"\x00" + b"\xff" * 8,
    ],
)
def test_lote_invalido(malo):
    with pytest.raises(LoteInvalido):
        decodificar(malo)


def test_no_se_codifica_un_paquete_de_otro_tamano():
    with pytest.raises(ValueError):
        codificar(Lote(0, 3, LOTE.paquetes))
