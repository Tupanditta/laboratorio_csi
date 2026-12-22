"""Grabar y revisar sesiones desde el panel, con todos los módulos en marcha (CU-08 y CU-09)."""

import pytest

from pruebas.test_captura_simulador import Laboratorio, esperar, parar
from pruebas.test_panel_vivo import cerrar_panel, lanzar_panel

pytestmark = pytest.mark.integracion
ANDANDO = {"nombre": "una persona andando", "tipo": "situacion"}


@pytest.fixture
def laboratorio(broker, conectar, tmp_path):
    laboratorio = Laboratorio(broker, conectar("ingesta"), tmp_path)
    yield laboratorio
    for proceso in laboratorio.procesos:
        proceso.kill()
        proceso.wait()


def registrar(cliente, sensor, antena):
    datos = {"id": sensor, "nombre": sensor, "uso": "deteccion", "antena": antena}
    assert cliente.post("/api/configuracion/sensores", json=datos).status_code == 201


def test_grabar_revisar_comparar_y_eliminar(laboratorio):
    modulos = {m: laboratorio.lanzar(m) for m in ("ingesta", "captura", "analisis")}
    proceso, cliente = lanzar_panel(laboratorio)
    simulador = laboratorio.simular(4000)
    registrar(cliente, "sim-1", "integrada")
    registrar(cliente, "sim-lab", "externa")
    salon = cliente.post("/api/configuracion/habitaciones", json={"nombre": "Salón"}).json()["id"]
    cliente.put("/api/configuracion/sensores/sim-lab/asignacion", json={"habitacion_id": salon})

    datos = {"nombre": "Prueba", "etiquetas": [ANDANDO],
             "sensores": [{"id": "sim-1"}, {"id": "sim-lab", "distancia_m": 3}]}  # fmt: skip
    sin_situacion = cliente.post("/api/sesiones", json=datos | {"etiquetas": []})
    assert sin_situacion.status_code == 409 and "situación" in sin_situacion.json()["detail"]
    desconocido = cliente.post("/api/sesiones", json=datos | {"sensores": [{"id": "c6-9"}]})
    assert desconocido.status_code == 422 and "c6-9" in desconocido.json()["detail"]

    def grabar():
        respuesta = esperar(
            lambda: (r := cliente.post("/api/sesiones", json=datos)).is_success and r
        )
        sesion = respuesta.json()["id"]

        def en_curso():
            estado = cliente.get("/api/sesiones").json()["grabacion"]["estado"]
            return estado and estado["sesion_id"] == sesion and estado["resultados"] > 40

        esperar(en_curso)
        repetida = cliente.post("/api/sesiones", json=datos)
        assert repetida.status_code == 409 and "Ya se está" in repetida.json()["detail"]
        assert cliente.delete(f"/api/sesiones/{sesion}").status_code == 409
        assert cliente.post(f"/api/sesiones/{sesion}/detener").status_code == 204
        return sesion

    primera = grabar()
    vista = cliente.get(f"/api/sesiones/{primera}").json()
    assert vista["estado"] == "completa"
    sensores = {s["id"]: s for s in vista["sensores"]}
    assert sensores["sim-lab"]["habitacion"] == "Salón"
    assert sensores["sim-lab"]["csi"]["recibidos"] > 40
    assert sensores["sim-lab"]["csi"]["perdidos"] == 0

    linea = cliente.get(f"/api/sesiones/{primera}/linea", params={"sensor": "sim-lab"}).json()
    medio = linea["resultados"][20]["instante"]
    momento = cliente.get(
        f"/api/sesiones/{primera}/instante", params={"sensor": "sim-lab", "instante": medio}
    ).json()
    assert len(momento["resultados"][0]["pasos"]) == 6 and len(momento["csi"]["real"]) == 64

    # Cambiar la antena después no cambia la que consta en la sesión (CU-08).
    cliente.patch("/api/configuracion/sensores/sim-1", json={"antena": "externa"})
    segunda = grabar()
    comparadas = cliente.get("/api/sesiones/comparar", params={"a": primera, "b": segunda}).json()
    assert comparadas["sensores"]["cambios"] == [
        {"sensor": "sim-1", "campo": "antena", "a": "integrada", "b": "externa"}
    ]

    cambios = {"nombre": "Otro nombre", "notas": "nota", "etiquetas": [ANDANDO]}
    assert cliente.put(f"/api/sesiones/{primera}", json=cambios).status_code == 204
    assert cliente.get(f"/api/sesiones/{primera}").json()["nombre"] == "Otro nombre"
    assert cliente.delete(f"/api/sesiones/{primera}").status_code == 204
    assert cliente.get(f"/api/sesiones/{primera}").status_code == 404

    # Sin `captura` se puede consultar, pero no cambiar (CU-09, A5).
    parar(modulos.pop("captura"))
    esperar(lambda: not cliente.get("/api/sesiones").json()["grabacion"]["disponible"])
    assert [s["id"] for s in cliente.get("/api/sesiones").json()["sesiones"]] == [segunda]
    fallo = cliente.delete(f"/api/sesiones/{segunda}", timeout=10)
    assert fallo.status_code == 503 and "grabación" in fallo.json()["detail"]

    cerrar_panel(laboratorio, proceso)
    for modulo in (simulador, *modulos.values()):
        parar(modulo)
