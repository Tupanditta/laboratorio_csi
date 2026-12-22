"""Algoritmos que interpretan la señal en el servidor (design.md, sección 8)."""

import os

VERSION = "0.3.0"

# Los cálculos son pequeños: más hilos solo gastarían memoria. Se indica antes de cargar NumPy.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
