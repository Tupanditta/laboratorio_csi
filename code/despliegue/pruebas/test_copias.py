import sqlite3
from contextlib import closing
from datetime import date, timedelta

import pytest

from despliegue.copias import copiar, main

HOY = date(2026, 5, 20)


@pytest.fixture
def datos(tmp_path):
    carpeta = tmp_path / "datos"
    carpeta.mkdir()
    for nombre in ("eventos.db", "casa.db", "captura.db"):
        with closing(sqlite3.connect(carpeta / nombre)) as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("CREATE TABLE t (x)")
            db.execute("INSERT INTO t VALUES (1)")
            db.commit()
    return carpeta


def filas(ruta):
    with closing(sqlite3.connect(ruta)) as db:
        return db.execute("SELECT count(*) FROM t").fetchone()[0]


def test_copia_todo_salvo_captura_aunque_se_este_escribiendo(datos, tmp_path):
    with closing(sqlite3.connect(datos / "eventos.db", isolation_level=None)) as escritor:
        escritor.execute("INSERT INTO t VALUES (2)")  # Confirmado, pero solo en el WAL.
        escritor.execute("BEGIN IMMEDIATE")
        escritor.execute("INSERT INTO t VALUES (3)")  # A medias: no debe aparecer.
        assert copiar(datos, tmp_path / "copias", HOY) == []
        escritor.execute("COMMIT")
    dia = tmp_path / "copias" / "2026-05-20"
    assert sorted(p.name for p in dia.iterdir()) == ["casa.db", "eventos.db"]
    assert filas(dia / "eventos.db") == 2
    assert dia.stat().st_mode & 0o077 == 0


def test_conserva_siete_dias_y_no_toca_lo_ajeno(datos, tmp_path):
    copias = tmp_path / "copias"
    (copias / "mi-carpeta").mkdir(parents=True)
    for n in range(9):
        assert copiar(datos, copias, HOY + timedelta(days=n)) == []
    assert sorted(p.name for p in copias.iterdir()) == [
        *((HOY + timedelta(days=n)).isoformat() for n in range(2, 9)),
        "mi-carpeta",
    ]


def test_una_base_estropeada_no_impide_las_demas_ni_borra_copias(datos, tmp_path):
    copias = tmp_path / "copias"
    for n in range(7):
        copiar(datos, copias, HOY - timedelta(days=n))
    (datos / "casa.db").write_bytes(b"esto no es una base" * 100)
    [fallo] = copiar(datos, copias, HOY + timedelta(days=1))
    assert fallo.startswith("casa.db")
    assert [p.name for p in (copias / "2026-05-21").iterdir()] == ["eventos.db"]
    assert len(list(copias.iterdir())) == 8
    # La copia buena de hoy no se pierde al repetirla con la base ya rota.
    copiar(datos, copias, HOY)
    assert filas(copias / "2026-05-20" / "casa.db") == 1


def test_avisa_si_no_hay_nada_que_copiar(tmp_path, capsys):
    assert main([str(tmp_path), str(tmp_path / "copias")]) == 1
    assert "no hay ninguna base" in capsys.readouterr().err
