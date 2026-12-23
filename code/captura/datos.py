"""Acceso a `captura.db`. Todo el SQL de la captura está aquí (base_datos.md, sección 6)."""

import os
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from captura.logica import Algoritmo, OrdenRechazada, Pendiente
from contratos.mensajes import Etiqueta, SensorSesion

# Cada elemento es una versión del esquema. Las ya publicadas no se modifican: se añade otra.
MIGRACIONES: tuple[tuple[str, ...], ...] = (
    (
        """CREATE TABLE sesion (
            id     INTEGER PRIMARY KEY,
            nombre TEXT    NOT NULL,
            notas  TEXT,
            inicio INTEGER NOT NULL,
            fin    INTEGER,
            estado TEXT    NOT NULL CHECK (estado IN ('en_curso', 'completa', 'interrumpida')),
            CHECK (fin IS NULL OR fin >= inicio),
            CHECK ((estado = 'en_curso') = (fin IS NULL))
        )""",
        "CREATE UNIQUE INDEX ux_sesion_en_curso ON sesion (estado) WHERE estado = 'en_curso'",
        """CREATE TABLE etiqueta (
            id     INTEGER PRIMARY KEY,
            nombre TEXT    NOT NULL UNIQUE COLLATE NOCASE,
            tipo   TEXT    NOT NULL CHECK (tipo IN ('situacion', 'configuracion'))
        )""",
        """CREATE TABLE sesion_etiqueta (
            sesion_id   INTEGER NOT NULL REFERENCES sesion (id) ON DELETE CASCADE,
            etiqueta_id INTEGER NOT NULL REFERENCES etiqueta (id),
            PRIMARY KEY (sesion_id, etiqueta_id)
        )""",
        "CREATE INDEX ix_sesion_etiqueta ON sesion_etiqueta (etiqueta_id)",
        """CREATE TABLE sesion_sensor (
            sesion_id   INTEGER NOT NULL REFERENCES sesion (id) ON DELETE CASCADE,
            sensor_id   TEXT    NOT NULL,
            habitacion  TEXT,
            antena      TEXT    NOT NULL CHECK (antena IN ('integrada', 'externa')),
            modo        TEXT    NOT NULL CHECK (modo IN ('router', 'placa_placa')),
            distancia_m REAL    CHECK (distancia_m > 0),
            PRIMARY KEY (sesion_id, sensor_id)
        )""",
        """CREATE TABLE sesion_algoritmo (
            id         INTEGER PRIMARY KEY,
            sesion_id  INTEGER NOT NULL REFERENCES sesion (id) ON DELETE CASCADE,
            nombre     TEXT    NOT NULL,
            version    TEXT    NOT NULL,
            parametros TEXT    NOT NULL CHECK (json_valid(parametros)),
            UNIQUE (sesion_id, nombre, version, parametros)
        )""",
        """CREATE TABLE lectura (
            sesion_id  INTEGER NOT NULL,
            sensor_id  TEXT    NOT NULL,
            secuencia  INTEGER NOT NULL,
            instante   INTEGER NOT NULL,
            puntuacion REAL    CHECK (puntuacion BETWEEN 0 AND 1),
            umbral     REAL    CHECK (umbral BETWEEN 0 AND 1),
            movimiento INTEGER CHECK (movimiento IN (0, 1)),
            PRIMARY KEY (sesion_id, sensor_id, secuencia),
            FOREIGN KEY (sesion_id, sensor_id)
                REFERENCES sesion_sensor (sesion_id, sensor_id) ON DELETE CASCADE
        )""",
        """CREATE TABLE lote_csi (
            sesion_id    INTEGER NOT NULL,
            sensor_id    TEXT    NOT NULL,
            secuencia    INTEGER NOT NULL,
            recibido_en  INTEGER NOT NULL,
            num_paquetes INTEGER NOT NULL CHECK (num_paquetes > 0),
            formato      INTEGER NOT NULL,
            datos        BLOB    NOT NULL,
            PRIMARY KEY (sesion_id, sensor_id, secuencia),
            FOREIGN KEY (sesion_id, sensor_id)
                REFERENCES sesion_sensor (sesion_id, sensor_id) ON DELETE CASCADE
        )""",
        """CREATE TABLE resultado (
            id           INTEGER PRIMARY KEY,
            algoritmo_id INTEGER NOT NULL REFERENCES sesion_algoritmo (id) ON DELETE CASCADE,
            sensor_id    TEXT,
            instante     INTEGER NOT NULL,
            conclusion   TEXT    NOT NULL,
            pasos        TEXT    NOT NULL CHECK (json_valid(pasos))
        )""",
        "CREATE INDEX ix_resultado ON resultado (algoritmo_id, instante)",
    ),
    (
        """CREATE TABLE carpeta (
            id     INTEGER PRIMARY KEY,
            nombre TEXT    NOT NULL UNIQUE COLLATE NOCASE
        )""",
        """CREATE TABLE sesion_carpeta (
            carpeta_id INTEGER NOT NULL REFERENCES carpeta (id) ON DELETE CASCADE,
            sesion_id  INTEGER NOT NULL REFERENCES sesion (id) ON DELETE CASCADE,
            PRIMARY KEY (carpeta_id, sesion_id)
        )""",
        "CREATE INDEX ix_sesion_carpeta ON sesion_carpeta (sesion_id)",
    ),
)
PAGINAS_POR_VEZ = 2000  # Unos 8 MB


class ErrorDeEsquema(Exception):
    pass


class Almacen:
    """Una sola conexión, que se usa siempre desde el mismo hilo."""

    def __init__(self, ruta: Path, espera_ms: int = 1000):
        ruta.parent.mkdir(parents=True, exist_ok=True)
        # Solo puede leerla el usuario que ejecuta los servicios.
        os.close(os.open(ruta, os.O_RDWR | os.O_CREAT, 0o600))
        self._ruta = ruta
        self._db = sqlite3.connect(ruta, isolation_level=None)
        self._db.execute(f"PRAGMA busy_timeout = {int(espera_ms)}")
        # Permite devolver al disco el espacio de una sesión eliminada (RF-16).
        # Solo tiene efecto si se indica antes de crear la primera tabla.
        self._db.execute("PRAGMA auto_vacuum = INCREMENTAL")
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA foreign_keys = ON")
        self._migrar()

    def _migrar(self) -> None:
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRACIONES):
            raise ErrorDeEsquema(
                f"{self._ruta} tiene la versión {version} y este programa conoce hasta la "
                f"{len(MIGRACIONES)}"
            )
        if 0 < version < len(MIGRACIONES):
            copia = self._ruta.with_name(f"{self._ruta.name}-copia-v{version}")
            os.close(os.open(copia, os.O_RDWR | os.O_CREAT, 0o600))
            with closing(sqlite3.connect(copia)) as destino:
                self._db.backup(destino)
        for numero in range(version, len(MIGRACIONES)):
            with self._transaccion():
                for sentencia in MIGRACIONES[numero]:
                    self._db.execute(sentencia)
                self._db.execute(f"PRAGMA user_version = {numero + 1}")

    @contextmanager
    def _transaccion(self) -> Iterator[None]:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    # --- Sesiones ---

    def iniciar(
        self,
        nombre: str,
        notas: str | None,
        etiquetas: Iterable[Etiqueta],
        sensores: Iterable[SensorSesion],
        inicio: int,
        carpetas: Iterable[int] = (),
    ) -> int:
        with self._transaccion():
            sesion_id = self._db.execute(
                "INSERT INTO sesion (nombre, notas, inicio, estado) VALUES (?, ?, ?, 'en_curso')",
                (nombre, notas, inicio),
            ).lastrowid
            assert sesion_id is not None
            self._etiquetar(sesion_id, etiquetas)
            self._db.executemany(
                "INSERT INTO sesion_sensor VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (sesion_id, s.sensor_id, s.habitacion, s.antena, s.modo, s.distancia_m)
                    for s in sensores
                ],
            )
            self._anadir_a_carpetas([sesion_id], carpetas)
        return sesion_id

    def _etiquetar(self, sesion_id: int, etiquetas: Iterable[Etiqueta]) -> None:
        # Se compara en Python porque SQLite solo iguala mayúsculas sin tildes.
        existentes = {
            nombre.casefold(): (identificador, nombre, tipo)
            for identificador, nombre, tipo in self._db.execute("SELECT * FROM etiqueta")
        }
        for etiqueta in etiquetas:
            if encontrada := existentes.get(etiqueta.nombre.casefold()):
                identificador, nombre, tipo = encontrada
                if tipo != etiqueta.tipo:
                    raise OrdenRechazada(f"La etiqueta «{nombre}» ya existe con otro tipo")
            else:
                identificador = self._db.execute(
                    "INSERT INTO etiqueta (nombre, tipo) VALUES (?, ?)",
                    (etiqueta.nombre, etiqueta.tipo),
                ).lastrowid
            self._db.execute(
                "INSERT INTO sesion_etiqueta VALUES (?, ?)", (sesion_id, identificador)
            )

    def _borrar_etiquetas_sin_uso(self) -> None:
        self._db.execute(
            "DELETE FROM etiqueta WHERE id NOT IN (SELECT etiqueta_id FROM sesion_etiqueta)"
        )

    def _comprobar_que_existe(self, sesion_id: int) -> None:
        if not self._db.execute("SELECT 1 FROM sesion WHERE id = ?", (sesion_id,)).fetchone():
            raise OrdenRechazada("Esa sesión no existe")

    def corregir(
        self, sesion_id: int, nombre: str, notas: str | None, etiquetas: Iterable[Etiqueta]
    ) -> None:
        with self._transaccion():
            self._comprobar_que_existe(sesion_id)
            self._db.execute(
                "UPDATE sesion SET nombre = ?, notas = ? WHERE id = ?", (nombre, notas, sesion_id)
            )
            self._db.execute("DELETE FROM sesion_etiqueta WHERE sesion_id = ?", (sesion_id,))
            self._etiquetar(sesion_id, etiquetas)
            self._borrar_etiquetas_sin_uso()

    def eliminar(self, sesion_id: int) -> None:
        with self._transaccion():
            self._comprobar_que_existe(sesion_id)
            self._db.execute("DELETE FROM sesion WHERE id = ?", (sesion_id,))
            self._borrar_etiquetas_sin_uso()

    # --- Carpetas ---

    def crear_carpeta(self, nombre: str) -> int:
        with self._transaccion():
            self._comprobar_carpeta_libre(nombre)
            carpeta_id = self._db.execute(
                "INSERT INTO carpeta (nombre) VALUES (?)", (nombre,)
            ).lastrowid
        assert carpeta_id is not None
        return carpeta_id

    def renombrar_carpeta(self, carpeta_id: int, nombre: str) -> None:
        with self._transaccion():
            self._comprobar_carpeta(carpeta_id)
            self._comprobar_carpeta_libre(nombre, carpeta_id)
            self._db.execute("UPDATE carpeta SET nombre = ? WHERE id = ?", (nombre, carpeta_id))

    def eliminar_carpeta(self, carpeta_id: int) -> None:
        """Sus sesiones se conservan."""
        with self._transaccion():
            self._comprobar_carpeta(carpeta_id)
            self._db.execute("DELETE FROM carpeta WHERE id = ?", (carpeta_id,))

    def organizar(
        self, sesiones: Iterable[int], anadir: Iterable[int], quitar: Iterable[int]
    ) -> None:
        """Mete esas sesiones en unas carpetas y las saca de otras. Todo o nada."""
        sesiones = list(sesiones)
        with self._transaccion():
            for sesion_id in sesiones:
                self._comprobar_que_existe(sesion_id)
            # Sacarlas de una carpeta que ya no existe no es un error: ya no están en ella.
            self._db.executemany(
                "DELETE FROM sesion_carpeta WHERE carpeta_id = ? AND sesion_id = ?",
                [(carpeta, sesion) for carpeta in quitar for sesion in sesiones],
            )
            self._anadir_a_carpetas(sesiones, anadir)

    def _anadir_a_carpetas(self, sesiones: list[int], carpetas: Iterable[int]) -> None:
        for carpeta_id in carpetas:
            self._comprobar_carpeta(carpeta_id)
            self._db.executemany(
                "INSERT INTO sesion_carpeta VALUES (?, ?) ON CONFLICT DO NOTHING",
                [(carpeta_id, sesion_id) for sesion_id in sesiones],
            )

    def _comprobar_carpeta(self, carpeta_id: int) -> None:
        if not self._db.execute("SELECT 1 FROM carpeta WHERE id = ?", (carpeta_id,)).fetchone():
            raise OrdenRechazada("Esa carpeta ya no existe")

    def _comprobar_carpeta_libre(self, nombre: str, propia: int | None = None) -> None:
        # Se compara en Python porque SQLite solo iguala mayúsculas sin tildes.
        for carpeta_id, otro in self._db.execute("SELECT id, nombre FROM carpeta"):
            if carpeta_id != propia and otro.casefold() == nombre.casefold():
                raise OrdenRechazada(f"Ya existe la carpeta «{otro}»")

    # --- Fin de una sesión ---

    def terminar(self, sesion_id: int, fin: int, completa: bool) -> None:
        with self._transaccion():
            self._db.execute(
                """UPDATE sesion SET estado = ?, fin = max(?, inicio)
                   WHERE id = ? AND estado = 'en_curso'""",
                ("completa" if completa else "interrumpida", fin, sesion_id),
            )

    def interrumpir_abierta(self) -> str | None:
        """Cierra la sesión que quedó a medias en su último dato. Devuelve su nombre."""
        with self._transaccion():
            fila = self._db.execute(
                "SELECT id, nombre FROM sesion WHERE estado = 'en_curso'"
            ).fetchone()
            if fila is None:
                return None
            self._db.execute(
                """UPDATE sesion SET estado = 'interrumpida', fin = max(inicio,
                       coalesce((SELECT max(instante) FROM lectura WHERE sesion_id = sesion.id), 0),
                       coalesce((SELECT max(recibido_en) FROM lote_csi
                                 WHERE sesion_id = sesion.id), 0))
                   WHERE id = ?""",
                (fila[0],),
            )
        return fila[1]

    # --- Datos ---

    def guardar(self, sesion_id: int, pendiente: Pendiente) -> None:
        """Guarda todo o nada: si falla, se puede repetir."""
        with self._transaccion():
            algoritmos = {
                algoritmo: self._algoritmo(sesion_id, algoritmo)
                for algoritmo in dict.fromkeys(
                    [*pendiente.algoritmos, *(r.algoritmo for r in pendiente.resultados)]
                )
            }
            self._db.executemany(
                "INSERT INTO lectura VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(sesion_id, *fila) for fila in pendiente.lecturas],
            )
            self._db.executemany(
                "INSERT INTO lote_csi VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(sesion_id, *fila) for fila in pendiente.csi],
            )
            self._db.executemany(
                """INSERT INTO resultado (algoritmo_id, sensor_id, instante, conclusion, pasos)
                   VALUES (?, ?, ?, ?, ?)""",
                [(algoritmos[algoritmo], *resto) for algoritmo, *resto in pendiente.resultados],
            )

    def _algoritmo(self, sesion_id: int, algoritmo: Algoritmo) -> int:
        self._db.execute(
            """INSERT INTO sesion_algoritmo (sesion_id, nombre, version, parametros)
               VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING""",
            (sesion_id, *algoritmo),
        )
        return self._db.execute(
            """SELECT id FROM sesion_algoritmo
               WHERE sesion_id = ? AND nombre = ? AND version = ? AND parametros = ?""",
            (sesion_id, *algoritmo),
        ).fetchone()[0]

    def devolver_espacio(self) -> None:
        """Devuelve al disco una parte del espacio libre, poco a poco para no bloquear."""
        if self._db.execute("PRAGMA freelist_count").fetchone()[0]:
            self._db.execute(f"PRAGMA incremental_vacuum({PAGINAS_POR_VEZ})").fetchall()

    def cerrar(self) -> None:
        self._db.close()
