from pathlib import Path

import pytest

from pruebas.dependencias import infracciones, infracciones_paginas

RAIZ = Path(__file__).resolve().parent.parent


def test_los_modulos_reales_estan_aislados():
    assert infracciones(RAIZ) == []


@pytest.mark.parametrize(
    ("archivo", "codigo", "permitido"),
    [
        ("ingesta/a.py", "import captura", False),
        ("ingesta/a.py", "from captura.datos import x", False),
        ("ingesta/a.py", "def f():\n    import captura.datos", False),
        ("ingesta/a.py", "from contratos import temas\nimport json\nfrom ingesta import b", True),
        ("contratos/a.py", "import ingesta", False),
        ("panel/estado/a.py", "from panel.historico import x", False),
        ("panel/estado/a.py", "from panel import historico", False),
        ("panel/estado/a.py", "from ..historico import x", False),
        ("panel/estado/a.py", "from .. import historico", False),
        ("panel/estado/a.py", "from ..comun import x\nfrom . import datos", True),
        ("panel/comun/a.py", "from panel.estado import x", False),
        ("panel/nucleo/a.py", "from panel.estado import x", True),
    ],
)
def test_detecta_infracciones(tmp_path, archivo, codigo, permitido):
    for carpeta in (
        "contratos",
        "ingesta",
        "captura",
        "panel/nucleo",
        "panel/comun",
        "panel/estado",
        "panel/historico",
    ):
        (tmp_path / carpeta).mkdir(parents=True)
    (tmp_path / archivo).write_text(codigo, encoding="utf-8")
    assert (infracciones(tmp_path) == []) is permitido


def test_las_paginas_reales_estan_aisladas():
    assert infracciones_paginas(RAIZ) == []


@pytest.mark.parametrize(
    ("archivo", "codigo", "permitido"),
    [
        ("estado/vistas/a.js", 'import { h } from "../comun/dom.js";', True),
        ("estado/vistas/a.js", 'import { b } from "./b.js";', True),
        ("estado/vistas/a.js", 'import { b } from "../historico/b.js";', False),
        ("estado/vistas/a.js", "await import(`../historico/${x}.js`);", False),
        ("estado/vistas/a.js", 'import x from "https://ejemplo.com/x.js";', False),
        ("comun/vistas/a.js", 'import { b } from "../estado/b.js";', False),
        ("comun/vistas/a.js", 'import u from "./uplot/uPlot.js";', True),
        ("nucleo/vistas/a.js", "await import(`../${seccion}/pagina.js`);", True),
    ],
)
def test_detecta_infracciones_en_paginas(tmp_path, archivo, codigo, permitido):
    ruta = tmp_path / "panel" / archivo
    ruta.parent.mkdir(parents=True)
    ruta.write_text(codigo, encoding="utf-8")
    assert (infracciones_paginas(tmp_path) == []) is permitido
