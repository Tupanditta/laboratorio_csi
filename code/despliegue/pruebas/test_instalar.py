import configparser
import re
import subprocess
import time

import pytest

from conftest import MOSQUITTO, Cliente, puerto_libre
from despliegue import instalar as i

ORIGEN = "https://servidor.ejemplo.ts.net"


@pytest.fixture
def rutas(tmp_path, monkeypatch):
    rutas = i.Rutas(tmp_path)
    rutas.config.mkdir(parents=True)
    rutas.broker_conf.parent.mkdir(parents=True)
    monkeypatch.setattr(i, "comprobar_ip_propia", lambda ip: None)
    monkeypatch.setattr(i, "origen_de_tailscale", lambda: None)
    return rutas


def guardar(rutas, texto):
    (rutas.config / "ajustes.env").write_text(texto)


def test_los_ajustes_se_conservan_al_actualizar(rutas):
    guardar(rutas, i.decidir_ajustes(rutas, ORIGEN, "192.168.1.10"))
    a_mano = (rutas.config / "ajustes.env").read_text() + "LAB_CONSERVACION_DIAS=30\n"
    guardar(rutas, a_mano)
    assert i.decidir_ajustes(rutas, None, None) == a_mano
    cambiado = i.leer_variables(i.decidir_ajustes(rutas, None, "ninguna"))
    assert cambiado == {i.ORIGEN: ORIGEN, i.IP_LAN: "", "LAB_CONSERVACION_DIAS": "30"}


def test_conserva_una_direccion_con_puerto(rutas):
    guardar(rutas, i.decidir_ajustes(rutas, f"{ORIGEN}:8443", None))
    assert i.leer_variables(i.decidir_ajustes(rutas, None, None))[i.ORIGEN] == f"{ORIGEN}:8443"


def test_el_origen_sale_de_tailscale_y_si_no_se_pide(rutas, monkeypatch):
    with pytest.raises(i.ErrorDeInstalacion, match="--origen"):
        i.decidir_ajustes(rutas, None, None)
    monkeypatch.setattr(i, "origen_de_tailscale", lambda: ORIGEN)
    assert i.leer_variables(i.decidir_ajustes(rutas, None, None))[i.ORIGEN] == ORIGEN


@pytest.mark.parametrize(
    "origen",
    [
        "http://s.e.ts.net",
        f"{ORIGEN}/",
        "https://ejemplo.com",
        f"{ORIGEN}\nX=1",
        f"{ORIGEN}:443",
        f"{ORIGEN}:",
    ],
)
def test_rechaza_direcciones_del_panel_que_no_sean_de_tailscale(origen):
    with pytest.raises(i.ErrorDeInstalacion):
        i.comprobar_origen(origen)


@pytest.mark.parametrize("ip", ["0.0.0.0", "127.0.0.1", "100.64.0.1", "8.8.8.8", "::1", "casa"])
def test_el_broker_solo_admite_direcciones_de_la_red_local(ip):
    with pytest.raises(i.ErrorDeInstalacion):
        i.comprobar_ip(ip)


def test_las_claves_se_conservan_y_cada_modulo_recibe_solo_la_suya(rutas):
    claves = i.guardar_claves(rutas, renovar=False)
    assert i.guardar_claves(rutas, renovar=False) == claves
    assert set(claves) == set(i.usuarios())
    for modulo in i.MODULOS:
        archivo = rutas.config / f"{modulo}.env"
        assert i.leer_variables(archivo.read_text()) == {i.variable(modulo): claves[modulo]}
        assert archivo.stat().st_mode & 0o777 == 0o600
    assert not set(i.guardar_claves(rutas, renovar=True).values()) & set(claves.values())


def test_no_sigue_si_mosquitto_tiene_otra_configuracion(rutas):
    if i.shutil.which("mosquitto_passwd") is None:
        pytest.skip("Mosquitto no está instalado")
    i.comprobar_servidor(rutas)
    (rutas.broker_conf.parent / "otra.conf").write_text("listener 1883\n")
    with pytest.raises(i.ErrorDeInstalacion, match="otra.conf"):
        i.comprobar_servidor(rutas)


def test_apparmor_deja_leer_las_claves_sin_perder_lo_que_hubiera(rutas):
    assert i.permitir_en_apparmor(rutas) is None  # Un Ubuntu sin ese perfil.
    perfil, propio = rutas.apparmor / "mosquitto", rutas.apparmor / "local/mosquitto"
    propio.parent.mkdir(parents=True)
    perfil.touch()
    propio.write_text("/otra/ruta r,")
    for _ in range(2):  # Repetir la instalación no duplica la regla.
        assert i.permitir_en_apparmor(rutas) == perfil
        assert propio.read_text() == f"/otra/ruta r,\n{rutas.broker}/* r,\n"


def test_conserva_la_version_anterior(rutas):
    for nombre in ("1", "2", "3"):
        version = rutas.programa / "versiones" / nombre
        version.mkdir(parents=True)
        i.activar_version(rutas, version)
    assert rutas.actual.resolve().name == "3"
    assert sorted(v.name for v in (rutas.programa / "versiones").iterdir()) == ["2", "3"]


def test_si_falla_la_preparacion_no_queda_nada_y_sigue_la_actual(rutas, monkeypatch):
    actual = rutas.programa / "versiones" / "1"
    actual.mkdir(parents=True)
    i.activar_version(rutas, actual)

    def fallar(*orden):
        raise i.ErrorDeInstalacion("sin red")

    monkeypatch.setattr(i, "ejecutar", fallar)
    with pytest.raises(i.ErrorDeInstalacion, match="sin red"):
        i.preparar_version(rutas, "2")
    assert rutas.actual.resolve() == actual
    assert [v.name for v in (rutas.programa / "versiones").iterdir()] == ["1"]


def test_los_servicios_coinciden_con_el_instalador(rutas):
    i.instalar_servicios(rutas)
    assert (rutas.systemd / "mosquitto.service.d/laboratorio-csi.conf").exists()
    assert (rutas.systemd / "laboratorio@analisis.service.d/limites.conf").exists()
    texto = (rutas.systemd / "laboratorio@.service").read_text()
    reales = i.Rutas()
    for esperado in (
        f"User={i.USUARIO}",
        f"WorkingDirectory={reales.actual}\n",
        f"EnvironmentFile={reales.config}/%i.env",
        f"LAB_MQTT_PUERTO={i.PUERTO_BROKER} LAB_DIR_DATOS={reales.datos}\n",
        "RestartSec=5",
        "StartLimitIntervalSec=0",
    ):
        assert esperado in texto
    for unidad in rutas.systemd.rglob("*"):
        if unidad.is_file():
            lector = configparser.RawConfigParser(strict=False)
            lector.read_string(unidad.read_text())
            assert lector.sections()


@pytest.mark.integracion
def test_mosquitto_acepta_la_configuracion_del_servidor(rutas):
    if MOSQUITTO is None:
        pytest.skip("Mosquitto no está instalado")
    puerto, claves = puerto_libre(), i.guardar_claves(rutas, renovar=False)
    i.configurar_broker(rutas, claves, "127.0.0.2", puerto)
    assert re.findall(r"^listener \d+ (.+)$", rutas.broker_conf.read_text(), re.M) == [
        "127.0.0.1",
        "127.0.0.2",
    ]
    proceso = subprocess.Popen([MOSQUITTO, "-c", str(rutas.broker_conf)], stderr=subprocess.DEVNULL)
    try:
        for intento in range(50):
            try:
                anonimo = Cliente(puerto)
                break
            except OSError:
                assert intento < 49 and proceso.poll() is None
                time.sleep(0.1)
        assert anonimo.motivo.is_failure
        placa = Cliente(puerto, "c6-1", claves["c6-1"])
        assert not placa.motivo.is_failure
        assert not placa.puede_publicar("lab/sensores/c6-2/status")
        for cliente in (anonimo, placa):
            cliente.cerrar()
    finally:
        proceso.terminate()
        proceso.wait(5)
