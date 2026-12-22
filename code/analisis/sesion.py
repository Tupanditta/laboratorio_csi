"""Repite el análisis de movimiento sobre una sesión: python -m analisis.sesion <número>"""

import argparse
import sys
from itertools import groupby
from operator import itemgetter

import numpy as np

from analisis.config import ErrorDeConfiguracion, leer_base, leer_umbral
from analisis.datos import SesionNoDisponible, lotes
from analisis.movimiento import Movimiento, Parametros
from contratos.csi import LoteInvalido, decodificar

MARGEN = 1.5  # Sobre el valor más alto con la habitación vacía.


def analizar(filas, parametros: Parametros) -> tuple[np.ndarray, np.ndarray, int]:
    """Valor resumen y conclusión de cada evaluación, y lotes que no se pueden leer."""
    algoritmo, resumenes, conclusiones, ilegibles = Movimiento(parametros), [], [], 0
    for _, instante, datos in filas:
        try:
            resultado = algoritmo.recibir(decodificar(datos), instante)
        except LoteInvalido:
            ilegibles += 1
            continue
        if resultado is not None:
            valores = {paso.nombre: paso.valor for paso in resultado.pasos}
            resumenes.append(valores["resumen"])
            conclusiones.append(resultado.conclusion == "movimiento")
    return np.array(resumenes), np.array(conclusiones), ilegibles


def main(argumentos: list[str] | None = None) -> int:
    opciones = argparse.ArgumentParser(prog="python -m analisis.sesion", description=__doc__)
    opciones.add_argument("sesion", type=int, help="número de la sesión")
    opciones.add_argument("--umbral", default=str(Parametros().umbral))
    elegidas = opciones.parse_args(argumentos)
    try:
        parametros = Parametros(umbral=leer_umbral(elegidas.umbral))
        filas = lotes(leer_base(), elegidas.sesion)
        vacia = True
        for sensor_id, suyas in groupby(filas, key=itemgetter(0)):
            vacia = False
            resumenes, conclusiones, ilegibles = analizar(suyas, parametros)
            print(f"\n{sensor_id}")
            if ilegibles:
                print(f"  Lotes que no se pueden leer: {ilegibles}")
            if not len(resumenes):
                print("  No hay datos suficientes para analizar")
                continue
            print(f"  Evaluaciones:    {len(resumenes)}")
            print(f"  Con movimiento:  {conclusiones.mean():.1%} (umbral {parametros.umbral:g})")
            print(f"  Valor resumen:   {np.median(resumenes):.4f} de mediana, "
                  f"{resumenes.max():.4f} de máximo")  # fmt: skip
            print(f"  Si la habitación estaba vacía, umbral propuesto: "
                  f"{resumenes.max() * MARGEN:.3f}")  # fmt: skip
        if vacia:
            print("La sesión no tiene CSI en bruto")
    except (ErrorDeConfiguracion, SesionNoDisponible) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
