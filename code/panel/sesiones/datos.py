"""Lectura de `captura.db`, en modo solo lectura (base_datos.md, sección 6)."""

import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from panel.comun.base import abrir_ajena

VERSION_CAPTURA = 2


class ArchivoNoDisponible(Exception):
    pass


def _objetos(cursor: sqlite3.Cursor) -> list[dict]:
    columnas = [columna[0] for columna in cursor.description]
    return [dict(zip(columnas, fila, strict=True)) for fila in cursor]


def _booleano(valor: int | None) -> bool | None:
    return None if valor is None else bool(valor)


class Archivo:
    def __init__(self, ruta: Path):
        self._ruta = ruta

    @contextmanager
    def _abrir(self) -> Iterator[sqlite3.Connection]:
        try:
            with abrir_ajena(self._ruta, VERSION_CAPTURA) as db:
                db.execute("BEGIN")  # Todas las consultas ven los mismos datos.
                yield db
        except (sqlite3.Error, OSError) as error:
            raise ArchivoNoDisponible(str(error)) from error

    def sesiones(
        self,
        etiquetas: Sequence[int] = (),
        carpeta: int | None = None,
        sin_carpeta: bool = False,
    ) -> list[dict]:
        """De la más reciente a la más antigua, solo las que tienen todas las etiquetas."""
        etiquetas = list(set(etiquetas))
        condiciones, valores = [], []
        if etiquetas:
            huecos = ", ".join("?" * len(etiquetas))
            condiciones.append(
                f"""(SELECT count(*) FROM sesion_etiqueta
                     WHERE sesion_id = sesion.id AND etiqueta_id IN ({huecos})) = ?"""
            )
            valores += [*etiquetas, len(etiquetas)]
        if carpeta is not None:
            condiciones.append("id IN (SELECT sesion_id FROM sesion_carpeta WHERE carpeta_id = ?)")
            valores.append(carpeta)
        if sin_carpeta:
            condiciones.append("id NOT IN (SELECT sesion_id FROM sesion_carpeta)")
        filtro = f"WHERE {' AND '.join(condiciones)}" if condiciones else ""
        with self._abrir() as db:
            sesiones = _objetos(
                db.execute(
                    f"""SELECT id, nombre, inicio, fin, estado FROM sesion {filtro}
                        ORDER BY inicio DESC, id DESC""",
                    valores,
                )
            )
            suyas: dict[int, list[dict]] = {}
            for sesion_id, *etiqueta in db.execute(
                """SELECT se.sesion_id, e.id, e.nombre, e.tipo
                   FROM sesion_etiqueta se JOIN etiqueta e ON e.id = se.etiqueta_id
                   ORDER BY e.tipo DESC, e.nombre"""
            ):
                suyas.setdefault(sesion_id, []).append(
                    dict(zip(("id", "nombre", "tipo"), etiqueta, strict=True))
                )
            carpetas: dict[int, list[dict]] = {}
            for sesion_id, carpeta_id, nombre in db.execute(
                """SELECT sc.sesion_id, c.id, c.nombre
                   FROM sesion_carpeta sc JOIN carpeta c ON c.id = sc.carpeta_id
                   ORDER BY c.nombre"""
            ):
                carpetas.setdefault(sesion_id, []).append({"id": carpeta_id, "nombre": nombre})
        return [
            sesion
            | {"etiquetas": suyas.get(sesion["id"], []), "carpetas": carpetas.get(sesion["id"], [])}
            for sesion in sesiones
        ]

    def carpetas(self) -> dict:
        """Cada carpeta con cuántas sesiones tiene, y cuántas hay en total y sin carpeta."""
        with self._abrir() as db:
            carpetas = _objetos(
                db.execute(
                    """SELECT c.id, c.nombre, count(sc.sesion_id) AS sesiones
                       FROM carpeta c LEFT JOIN sesion_carpeta sc ON sc.carpeta_id = c.id
                       GROUP BY c.id ORDER BY c.nombre"""
                )
            )
            total, sin_carpeta = db.execute(
                """SELECT count(*), count(*) FILTER (
                       WHERE id NOT IN (SELECT sesion_id FROM sesion_carpeta)) FROM sesion"""
            ).fetchone()
        return {"carpetas": carpetas, "total": total, "sin_carpeta": sin_carpeta}

    def etiquetas(self) -> list[dict]:
        with self._abrir() as db:
            return _objetos(
                db.execute(
                    """SELECT e.id, e.nombre, e.tipo, count(se.sesion_id) AS sesiones
                       FROM etiqueta e LEFT JOIN sesion_etiqueta se ON se.etiqueta_id = e.id
                       GROUP BY e.id ORDER BY e.tipo DESC, e.nombre"""
                )
            )

    def nombre(self, sesion_id: int) -> str | None:
        with self._abrir() as db:
            fila = db.execute("SELECT nombre FROM sesion WHERE id = ?", (sesion_id,)).fetchone()
        return fila and fila[0]

    def sesion(self, sesion_id: int) -> dict | None:
        """La sesión con su configuración y cuántos datos tiene."""
        with self._abrir() as db:
            filas = _objetos(
                db.execute(
                    "SELECT id, nombre, notas, inicio, fin, estado FROM sesion WHERE id = ?",
                    (sesion_id,),
                )
            )
            if not filas:
                return None
            etiquetas = _objetos(
                db.execute(
                    """SELECT e.id, e.nombre, e.tipo
                       FROM sesion_etiqueta se JOIN etiqueta e ON e.id = se.etiqueta_id
                       WHERE se.sesion_id = ? ORDER BY e.tipo DESC, e.nombre""",
                    (sesion_id,),
                )
            )
            sensores = _objetos(
                db.execute(
                    """SELECT sensor_id AS id, habitacion, antena, modo, distancia_m
                       FROM sesion_sensor WHERE sesion_id = ? ORDER BY sensor_id""",
                    (sesion_id,),
                )
            )
            carpetas = _objetos(
                db.execute(
                    """SELECT c.id, c.nombre
                       FROM sesion_carpeta sc JOIN carpeta c ON c.id = sc.carpeta_id
                       WHERE sc.sesion_id = ? ORDER BY c.nombre""",
                    (sesion_id,),
                )
            )
            for sensor in sensores:
                for clave, tabla in (("lecturas", "lectura"), ("csi", "lote_csi")):
                    # La secuencia empieza en 0 y cada hueco es un dato perdido.
                    recibidos, ultima = db.execute(
                        f"""SELECT count(*), coalesce(max(secuencia) + 1, 0) FROM {tabla}
                            WHERE sesion_id = ? AND sensor_id = ?""",
                        (sesion_id, sensor["id"]),
                    ).fetchone()
                    sensor[clave] = {"recibidos": recibidos, "perdidos": ultima - recibidos}
            algoritmos = _objetos(
                db.execute(
                    """SELECT nombre, version, parametros,
                              (SELECT count(*) FROM resultado WHERE algoritmo_id = a.id)
                                  AS resultados
                       FROM sesion_algoritmo a WHERE sesion_id = ? ORDER BY nombre, id""",
                    (sesion_id,),
                )
            )
        for algoritmo in algoritmos:
            algoritmo["parametros"] = json.loads(algoritmo["parametros"])
        return filas[0] | {
            "etiquetas": etiquetas, "carpetas": carpetas, "sensores": sensores,
            "algoritmos": algoritmos,
        }  # fmt: skip

    def lecturas(
        self, sesion_id: int, sensor_id: str, desde: int, hasta: int, maximo: int
    ) -> list[dict]:
        with self._abrir() as db:
            filas = _objetos(
                db.execute(
                    """SELECT secuencia, instante, puntuacion, umbral, movimiento FROM lectura
                       WHERE sesion_id = ? AND sensor_id = ? AND instante BETWEEN ? AND ?
                       ORDER BY secuencia LIMIT ?""",
                    (sesion_id, sensor_id, desde, hasta, maximo),
                )
            )
        return [fila | {"movimiento": _booleano(fila["movimiento"])} for fila in filas]

    def resultados(
        self, sesion_id: int, sensor_id: str, desde: int, hasta: int, maximo: int
    ) -> list[dict]:
        with self._abrir() as db:
            filas = _objetos(
                db.execute(
                    """SELECT a.nombre AS algoritmo, a.version, r.instante, r.conclusion, r.pasos
                       FROM resultado r JOIN sesion_algoritmo a ON a.id = r.algoritmo_id
                       WHERE a.sesion_id = ? AND r.sensor_id = ? AND r.instante BETWEEN ? AND ?
                       ORDER BY r.instante, r.id LIMIT ?""",
                    (sesion_id, sensor_id, desde, hasta, maximo),
                )
            )
        return [fila | {"pasos": json.loads(fila["pasos"])} for fila in filas]

    def en_instante(self, sesion_id: int, sensor_id: str, instante: int) -> dict:
        """Lo último que se había recibido de cada cosa en ese momento."""
        with self._abrir() as db:
            lecturas = _objetos(
                db.execute(
                    """SELECT secuencia, instante, puntuacion, umbral, movimiento FROM lectura
                       WHERE sesion_id = ? AND sensor_id = ? AND instante <= ?
                       ORDER BY secuencia DESC LIMIT 1""",
                    (sesion_id, sensor_id, instante),
                )
            )
            lotes = _objetos(
                db.execute(
                    """SELECT secuencia, recibido_en AS instante, datos FROM lote_csi
                       WHERE sesion_id = ? AND sensor_id = ? AND recibido_en <= ?
                       ORDER BY secuencia DESC LIMIT 1""",
                    (sesion_id, sensor_id, instante),
                )
            )
            resultados = _objetos(
                db.execute(
                    """SELECT a.nombre AS algoritmo, a.version, a.parametros, r.instante,
                              r.conclusion, r.pasos
                       FROM sesion_algoritmo a JOIN resultado r ON r.id = (
                           SELECT id FROM resultado WHERE algoritmo_id = a.id
                               AND sensor_id = ? AND instante <= ?
                           ORDER BY instante DESC, id DESC LIMIT 1)
                       WHERE a.sesion_id = ? ORDER BY a.nombre, r.instante DESC""",
                    (sensor_id, instante, sesion_id),
                )
            )
        for resultado in resultados:
            resultado["pasos"] = json.loads(resultado["pasos"])
            resultado["parametros"] = json.loads(resultado["parametros"])
        for lectura in lecturas:
            lectura["movimiento"] = _booleano(lectura["movimiento"])
        return {
            "lectura": lecturas[0] if lecturas else None,
            "lote": lotes[0] if lotes else None,
            "resultados": resultados,
        }
