"""Las páginas en un navegador real, con todo en marcha, en ordenador y en móvil."""

import os
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from panel.acceso.datos import Almacen
from panel.acceso.logica import Acceso
from panel.comun.seccion import Papel
from pruebas.test_captura_simulador import Laboratorio, esperar, parar
from pruebas.test_panel_vivo import CLAVE, lanzar_panel

pytestmark = pytest.mark.integracion
MOVIL = {"width": 390, "height": 844}
ORDENADOR = {"width": 1280, "height": 900}
ANCHOS = (360, 390, 1280)
# Lo que se puede pulsar y mide menos de 44 px (RNF-28). Una casilla cuenta con su etiqueta.
PEQUENOS = """() => [...document.querySelectorAll("a, button, summary, select, input, textarea")]
    .filter((n) => n.checkVisibility() && !n.matches(".saltar"))
    .map((n) => [n, (n.type === "checkbox" ? n.closest("label") : n).getBoundingClientRect()])
    .filter(([, r]) => r.width < 43.5 || r.height < 43.5)
    .map(([n, r]) => `${n.tagName} ${n.textContent || n.id} ${r.width}x${r.height}`)"""
# Con una carpeta aquí, se guarda además una imagen de cada pantalla.
NAVEGADOR = os.environ.get("LAB_NAVEGADOR", "chromium")  # O `firefox`
CAPTURAS = os.environ.get("LAB_CAPTURAS")


@pytest.fixture(scope="module")
def navegador():
    # El navegador está dentro del entorno virtual (README).
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "0")
    with sync_playwright() as p:
        try:
            abierto = getattr(p, NAVEGADOR).launch()
        except Exception as error:
            pytest.skip(f"Falta el navegador de pruebas: {error}")
        yield abierto
        abierto.close()


def simular(laboratorio):
    return laboratorio.lanzar(
        "simulador", "movimiento", "--sensores", "2", "--laboratorio", "--duracion", "4000"
    )


@pytest.fixture
def laboratorio(broker, conectar, tmp_path):
    laboratorio = Laboratorio(broker, conectar("ingesta"), tmp_path)
    yield laboratorio
    for proceso in laboratorio.procesos:
        proceso.kill()
        proceso.wait()


class Ventana:
    """Una página en la que cualquier error de JavaScript o de seguridad es un fallo."""

    def __init__(self, navegador, origen, tamano=ORDENADOR, tema="light"):
        self.contexto = navegador.new_context(
            base_url=origen, viewport=tamano, color_scheme=tema, locale="es-ES"
        )
        self.contexto.set_default_timeout(10_000)
        self.p = self.contexto.new_page()
        self.errores, self.ajenas = [], []
        self.p.on("pageerror", lambda e: self.errores.append(str(e)))
        self.p.on("console", self._anotar)
        self.p.on(
            "request",
            lambda r: None if r.url.startswith(origen) else self.ajenas.append(r.url),
        )

    def _anotar(self, mensaje):
        # Chromium también anota aquí las respuestas de rechazo, que la página ya explica.
        if mensaje.type == "error" and "Failed to load resource" not in mensaje.text:
            self.errores.append(mensaje.text)

    def entrar(self, nombre="admin", ruta="/"):
        self.p.goto(ruta)
        self.p.get_by_label("Usuario").fill(nombre)
        self.p.get_by_label("Contraseña", exact=True).fill(CLAVE)
        self.p.get_by_role("button", name="Entrar").click()
        self.p.wait_for_url(lambda url: "/entrar" not in url)
        return self

    def foto(self, nombre):
        """Comprueba que cabe a todos los anchos y, si se piden, guarda las imágenes."""
        tamano = self.p.viewport_size
        for ancho in ANCHOS:
            self.p.set_viewport_size({"width": ancho, "height": 844 if ancho < 840 else 900})
            self.p.wait_for_timeout(250)
            sobra = self.p.evaluate(
                "document.documentElement.scrollWidth - document.documentElement.clientWidth"
            )
            if CAPTURAS and ancho != 360:
                # Con la ventana tan alta como la página, las barras fijas no tapan nada.
                largo = self.p.evaluate("document.documentElement.scrollHeight")
                self.p.set_viewport_size({"width": ancho, "height": largo})
                aparato = "ordenador" if ancho > 840 else "movil"
                for tema in ("claro", "oscuro"):
                    if self.p.evaluate("document.documentElement.dataset.tema") != tema:
                        self.p.evaluate("cambiarTema()")
                    self.p.wait_for_timeout(200)
                    ruta = Path(CAPTURAS) / f"{nombre}-{aparato}-{tema}.png"
                    self.p.screenshot(path=ruta, full_page=True)
            if ancho == 390:
                assert self.p.evaluate(PEQUENOS) == [], f"{nombre}: demasiado pequeño para el dedo"
            assert sobra <= 0, f"{nombre} se sale a {ancho} px"
        self.p.set_viewport_size(tamano)

    def correcta(self):
        assert self.errores == []
        assert self.ajenas == []  # RES-31


CASA = (
    ("sim-1", "Mesa", "Salón", "deteccion"),
    ("sim-2", "Nevera", "Cocina", "deteccion"),
    ("sim-lab", "Placa de pruebas", "Dormitorio de invitados", "laboratorio"),
)


@pytest.fixture
def vacio(laboratorio):
    """Todos los módulos en marcha, sin nada configurado ni simulador."""
    for modulo in ("ingesta", "captura", "analisis"):
        laboratorio.lanzar(modulo)
    _, api = lanzar_panel(laboratorio)
    return laboratorio, api, str(api.base_url).rstrip("/")


@pytest.fixture
def casa(vacio):
    """Además, con sensores enviando datos y ya asignados."""
    laboratorio, api, origen = vacio
    simular(laboratorio)
    for sensor, nombre, habitacion, uso in CASA:
        ficha = {"id": sensor, "nombre": nombre, "uso": uso, "antena": "integrada"}
        assert api.post("/api/configuracion/sensores", json=ficha).is_success
        nueva = api.post("/api/configuracion/habitaciones", json={"nombre": habitacion}).json()
        ruta = f"/api/configuracion/sensores/{sensor}/asignacion"
        assert api.put(ruta, json={"habitacion_id": nueva["id"]}).is_success
    esperar(lambda: len(api.get("/api/laboratorio").json()["sensores"]) == 3)
    return laboratorio, api, origen


def test_entrar_y_configurar(vacio, navegador):
    laboratorio, api, origen = vacio
    v = Ventana(navegador, origen)
    p = v.p
    # --- Entrar (CU-13) ---
    p.goto("/salud")
    assert "/entrar?ir=%2Fsalud" in p.url
    p.get_by_label("Usuario").fill("admin")
    p.get_by_label("Contraseña", exact=True).fill("Mala-Clave-1")
    p.get_by_role("button", name="Entrar").click()
    expect(p.get_by_role("alert")).to_have_text("Usuario o contraseña incorrectos")
    expect(p.get_by_label("Usuario")).to_have_value("admin")
    expect(p.get_by_label("Contraseña", exact=True)).to_have_value("")
    v.foto("entrar")
    p.get_by_label("Contraseña", exact=True).fill(CLAVE)
    p.keyboard.press("Enter")
    p.wait_for_url("**/salud")

    # --- Sin nada configurado ---
    expect(p.get_by_text("Todavía no hay sensores registrados.")).to_be_visible()
    p.goto("/estado")
    expect(p.get_by_text("Todavía no hay habitaciones con sensor.")).to_be_visible()
    v.foto("estado-sin-habitaciones")

    # --- Configuración (CU-05) ---
    simular(laboratorio)
    esperar(lambda: len(api.get("/api/configuracion").json()["no_registrados"] or []) >= 3)
    p.get_by_role("link", name="Ir a Configuración").click()
    expect(p.get_by_role("heading", name="Sin registrar")).to_be_visible()
    v.foto("configuracion-sin-registrar")
    for nombre in ("Salón", "Cocina", "Dormitorio de invitados"):
        p.get_by_role("button", name="Añadir habitación").click()
        p.get_by_role("dialog").get_by_label("Nombre").fill(nombre)
        p.get_by_role("button", name="Guardar").click()
        expect(p.get_by_role("heading", name=nombre, exact=True)).to_be_visible()
    p.get_by_role("button", name="Añadir habitación").click()
    p.get_by_role("dialog").get_by_label("Nombre").fill("Salón")
    p.get_by_role("button", name="Guardar").click()
    expect(p.get_by_role("dialog")).to_contain_text("Ya existe una habitación")
    expect(p.get_by_role("dialog").get_by_label("Nombre")).to_have_value("Salón")
    p.get_by_role("button", name="Cancelar").click()
    for sensor, nombre, habitacion, uso in (
        ("sim-1", "Mesa", "Salón", "Detección"),
        ("sim-2", "Nevera", "Cocina", "Detección"),
        ("sim-lab", "Placa de pruebas", "Dormitorio de invitados", "Laboratorio"),
    ):
        p.get_by_role("button", name=f"Registrar {sensor}", exact=True).click()
        ventana = p.get_by_role("dialog")
        ventana.get_by_label("Nombre", exact=True).fill(nombre)
        ventana.get_by_label("Uso").select_option(label=uso)
        ventana.get_by_label("Habitación").select_option(label=habitacion)
        if sensor == "sim-1":
            v.foto("configuracion-registrar")
        ventana.get_by_role("button", name="Guardar").click()
        expect(ventana).to_have_count(0)
    expect(p.get_by_role("heading", name="Sin registrar")).to_have_count(0)
    p.get_by_role("button", name="Elegir la habitación de Mesa").click()
    p.get_by_role("dialog").get_by_label("Habitación").select_option(label="Cocina")
    p.get_by_role("button", name="Guardar").click()
    expect(p.get_by_role("dialog")).to_contain_text("Ahora está en «Salón»")
    v.foto("configuracion-trasladar")
    p.get_by_role("button", name="Cancelar").click()
    assert {s["id"]: s for s in api.get("/api/configuracion").json()["sensores"]}["sim-1"][
        "habitacion_id"
    ] == 1
    v.foto("configuracion")

    v.correcta()


def test_laboratorio(casa, navegador):
    v = Ventana(navegador, casa[2]).entrar(ruta="/laboratorio")
    p = v.p
    expect(p.get_by_text("Sensor simulado")).to_be_visible()
    expect(p.get_by_text("Experimental")).to_be_visible()
    assert "sensor=sim-lab" in p.url
    expect(p.get_by_role("heading", name="6. Decisión")).to_be_visible()
    p.wait_for_timeout(12_000)
    v.foto("laboratorio")
    p.get_by_role("button", name="Pausar").click()
    p.wait_for_timeout(300)
    antes = p.locator(".pasos .lectura").all_inner_texts()
    p.wait_for_timeout(1000)
    assert p.locator(".pasos .lectura").all_inner_texts() == antes
    p.get_by_role("button", name="Reanudar").click()
    p.wait_for_timeout(1000)
    assert p.locator(".pasos .lectura").all_inner_texts() != antes
    p.get_by_label("Sensor", exact=True).select_option("sim-1")
    expect(p.get_by_text("dentro de la placa y no se puede ver")).to_be_visible()
    p.wait_for_timeout(5000)
    v.foto("laboratorio-espectre")

    v.correcta()


def test_sesiones(casa, navegador):
    v = Ventana(navegador, casa[2])
    v.entrar(ruta="/laboratorio?sensor=sim-lab")
    p = v.p
    p.get_by_role("link", name="Grabar sesión").click()
    p.get_by_role("button", name="Empezar a grabar").click()
    expect(p.get_by_text("Escribe un nombre")).to_be_visible()

    def grabar(nombre, situacion, sensores, segundos):
        p.get_by_label("Nombre").fill(nombre)
        p.get_by_label("Situación").fill(situacion)
        for sensor in sensores:
            p.get_by_role("checkbox", name=sensor).check()
        if nombre.startswith("Paseo"):
            p.get_by_label("Distancia").first.fill("3,5")
            v.foto("sesion-nueva")
        p.get_by_role("button", name="Empezar a grabar").click()
        p.wait_for_url("**/sesiones?sesion=*")
        expect(p.get_by_role("region", name="Grabación en curso")).to_contain_text(nombre)
        p.wait_for_timeout(segundos * 1000)
        if nombre.startswith("Paseo"):
            v.foto("sesion-grabando")
        p.get_by_role("button", name="Detener").click()
        expect(p.get_by_role("heading", name="4. Conclusión")).to_be_visible()

    grabar("Paseo por el salón", "una persona andando", ["Mesa"], 20)
    expect(p.get_by_role("heading", name="6. Decisión")).to_be_visible()
    v.foto("sesion")
    cursor = p.get_by_role("slider")
    antes = p.locator(".linea .numero").inner_text()
    cursor.press("ArrowRight")
    assert p.locator(".linea .numero").inner_text() != antes
    p.get_by_label("Sensor", exact=True).select_option("sim-1")
    expect(p.get_by_text("dentro de la placa y no se puede ver")).to_be_visible()

    p.goto("/sesiones?nueva=1&sensor=sim-lab")
    grabar("Habitación en calma", "nadie en la habitación", [], 8)
    p.get_by_role("button", name="Corregir").click()
    p.get_by_role("dialog").get_by_label("Notas").fill("Con la puerta cerrada")
    p.get_by_role("dialog").get_by_role("button", name="Guardar").click()
    expect(p.get_by_role("main")).to_contain_text("Con la puerta cerrada")

    p.get_by_role("link", name="Todas las sesiones").click()
    expect(p.locator(".lista li")).to_have_count(2)
    p.get_by_role("button", name="una persona andando").click()
    expect(p.locator(".lista li")).to_have_count(1)
    p.get_by_role("button", name="una persona andando").click()
    expect(p.locator(".lista li")).to_have_count(2)
    for casilla in p.locator(".lista input").all():
        casilla.check()
    v.foto("sesiones")
    p.get_by_role("link", name="Comparar").click()
    expect(p.get_by_role("heading", name="Diferencias")).to_be_visible()
    expect(p.locator("canvas")).to_have_count(2)
    v.foto("sesiones-comparar")

    p.goto("/sesiones?sesion=2")
    p.get_by_role("button", name="Eliminar").click()
    p.get_by_role("dialog").get_by_role("button", name="Eliminar").click()
    p.wait_for_url("**/sesiones")
    expect(p.locator(".lista li")).to_have_count(1)

    parar(casa[0].procesos[1])  # `captura`
    p.goto("/sesiones?sesion=1")
    expect(p.get_by_role("button", name="Eliminar")).to_be_disabled()
    expect(p.get_by_role("heading", name="4. Conclusión")).to_be_visible()
    v.correcta()


def test_carpetas(casa, navegador):
    laboratorio, api, origen = casa
    situacion = {"nombre": "una persona andando", "tipo": "situacion"}
    for nombre in ("Paseo por el salón", "Habitación en calma"):
        datos = {"nombre": nombre, "etiquetas": [situacion], "sensores": [{"id": "sim-lab"}]}
        sesion = esperar(lambda d=datos: (r := api.post("/api/sesiones", json=d)).is_success and r)
        assert api.post(f"/api/sesiones/{sesion.json()['id']}/detener").is_success
    v = Ventana(navegador, origen).entrar(ruta="/sesiones")
    p = v.p
    expect(p.locator(".lista li")).to_have_count(2)
    for casilla in p.locator(".lista input").all():
        casilla.check()
    carpetas = p.get_by_role("navigation", name="Carpetas")
    p.get_by_role("button", name="Carpetas", exact=True).click()
    p.get_by_role("dialog").get_by_label("Nombre de la carpeta nueva").fill("Pruebas de antena")
    p.get_by_role("dialog").get_by_role("button", name="Guardar").click()
    carpetas.get_by_role("button", name="Nueva carpeta").click()
    p.get_by_role("dialog").get_by_label("Nombre").fill("pruebas de ANTENA")
    p.get_by_role("dialog").get_by_role("button", name="Guardar").click()
    expect(p.get_by_role("dialog")).to_contain_text("Ya existe la carpeta")
    p.get_by_role("dialog").get_by_label("Nombre").fill("Salón")
    p.get_by_role("dialog").get_by_role("button", name="Guardar").click()
    expect(p.get_by_text("Esta carpeta está vacía")).to_be_visible()
    # Una sesión en dos carpetas a la vez.
    carpetas.get_by_role("button", name="Todas").click()
    p.get_by_role("checkbox", name="Paseo por el salón").check()
    p.get_by_role("button", name="Carpetas", exact=True).click()
    expect(p.get_by_role("dialog").get_by_label("Pruebas de antena")).to_be_checked()
    p.get_by_role("dialog").get_by_label("Salón").check()
    v.foto("sesiones-elegir-carpetas")
    p.get_by_role("dialog").get_by_role("button", name="Guardar").click()
    expect(carpetas.get_by_role("button", name="Salón 1")).to_be_visible()
    v.foto("sesiones-carpetas")
    carpetas.get_by_role("button", name="Pruebas de antena 2").click()
    expect(p.get_by_role("heading", name="Pruebas de antena")).to_be_visible()
    expect(p.locator(".lista li")).to_have_count(2)
    assert "carpeta=1" in p.url
    # Con una marcada a medias, guardar sin tocarla no cambia nada.
    for casilla in p.locator(".lista input").all():
        casilla.check()
    p.get_by_role("button", name="Carpetas", exact=True).click()
    a_medias = p.get_by_role("dialog").get_by_label("Salón")
    assert a_medias.evaluate("n => n.indeterminate")
    p.get_by_role("dialog").get_by_role("button", name="Guardar").click()
    expect(carpetas.get_by_role("button", name="Salón 1")).to_be_visible()
    v.foto("sesiones-carpeta")
    # Eliminar la carpeta conserva las sesiones.
    p.get_by_role("button", name="Eliminar carpeta").click()
    p.get_by_role("dialog").get_by_role("button", name="Eliminar").click()
    expect(carpetas.get_by_role("button", name="Todas 2")).to_be_visible()
    expect(carpetas.get_by_role("button", name="Sin carpeta 1")).to_be_visible()
    # Desde una carpeta, la sesión nueva ya la lleva elegida; desde su página se puede cambiar.
    carpetas.get_by_role("button", name="Salón 1").click()
    expect(p.locator(".lista li")).to_have_count(1)
    p.get_by_role("link", name="Nueva sesión").click()
    expect(p.get_by_role("group", name="Carpetas").get_by_label("Salón")).to_be_checked()
    p.goto("/sesiones?sesion=1")
    expect(p.locator(".en-carpeta")).to_have_text(["Salón"])
    p.get_by_role("button", name="Carpetas", exact=True).click()
    p.get_by_role("dialog").get_by_label("Salón").uncheck()
    p.get_by_role("dialog").get_by_role("button", name="Guardar").click()
    expect(p.locator(".en-carpeta")).to_have_count(0)

    parar(laboratorio.procesos[1])  # `captura`
    p.goto("/sesiones")
    expect(p.get_by_role("button", name="Nueva carpeta")).to_be_disabled()
    v.correcta()


def test_estado_historico_y_salud(casa, navegador):
    laboratorio, _, origen = casa
    v = Ventana(navegador, origen).entrar(ruta="/estado")
    p = v.p
    p.wait_for_timeout(15_000)
    p.goto("/estado")
    expect(p.locator(".habitaciones li")).to_have_count(2)  # La de laboratorio no detecta.
    v.foto("estado")
    p.goto("/historico")
    expect(p.locator(".dias li").first).to_be_visible()
    v.foto("historico")
    p.get_by_label("Periodo").select_option("ayer")
    expect(p.get_by_text("No hay movimientos en este periodo")).to_be_visible()
    assert "periodo=ayer" in p.url
    p.goto("/salud")
    expect(p.get_by_text("Simulador")).to_be_visible()
    v.foto("salud")
    parar(laboratorio.procesos[1])  # `captura`
    expect(p.get_by_text("No funciona Captura").first).to_be_visible(timeout=20_000)
    v.foto("salud-fallo")
    v.correcta()


def test_residente_y_panel_caido(casa, navegador):
    laboratorio, _, origen = casa
    Acceso(Almacen(laboratorio.datos / "acceso.db")).crear_cuenta(
        "residente", Papel.RESIDENTE, CLAVE
    )
    r = Ventana(navegador, origen, MOVIL, "dark").entrar("residente", "/historico?periodo=hoy")
    assert r.p.url.endswith("/historico?periodo=hoy")
    assert r.p.locator(".barra a").all_inner_texts() == ["Estado", "Histórico"]
    r.correcta()
    r.p.goto("/laboratorio")
    expect(r.p.get_by_text("No tienes permiso")).to_be_visible()
    r.foto("sin-permiso")
    r.p.get_by_role("link", name="Ir al inicio").click()
    expect(r.p.locator(".habitaciones li").first).to_be_visible()

    # --- Se cae el panel y vuelve ---
    panel = laboratorio.procesos[3]
    panel.terminate()
    panel.wait(10)
    expect(r.p.get_by_text("Sin conexión con el panel")).to_be_visible()
    r.foto("estado-sin-conexion")
    laboratorio.lanzar("panel", espera="Uvicorn running")
    expect(r.p.get_by_text("Sin conexión con el panel")).to_be_hidden(timeout=20_000)
    r.p.get_by_label("Cuenta de residente").click()
    r.p.get_by_role("button", name="Cerrar sesión").click()
    r.p.wait_for_url("**/entrar")
    r.p.goto("/estado")
    assert "/entrar?ir=%2Festado" in r.p.url


def test_historico_por_partes(vacio, navegador):
    """Con respuestas preparadas: casos que tardarían días en darse."""
    v = Ventana(navegador, vacio[2]).entrar()
    p, hostil = v.p, "<img src=x onerror=alert(1)>"
    base = 1_790_000_000_000
    comun = {"desde": base - 10_000_000, "hasta": base}

    def evento(n, minutos, **datos):
        inicio = base - minutos * 60_000
        return {
            "id": str(n), "habitacion_id": 1, "sensor_id": "sim-1", "inicio": inicio,
            "estimado": False, "fin": inicio + 90_000, "motivo_cierre": "normal",
            "en_curso": False,
        } | datos  # fmt: skip

    primera = [evento(1, 1, fin=None, en_curso=True), evento(2, 10, motivo_cierre="sin_conexion")]
    segunda = [evento(3, 30, fin=None, estimado=True), evento(4, 50, habitacion_id=None)]
    pedidos = []

    def eventos(ruta):
        pedidos.append(ruta.request.url)
        mas = "cursor=" in ruta.request.url
        ruta.fulfill(
            json=comun
            | {"eventos": segunda if mas else primera, "siguiente": None if mas else "1:2"}
        )

    hueco = {"habitacion_id": 1, "sensor_id": "sim-1", "tipo": "sin_datos"}
    huecos = [
        hueco | {"inicio": base - m * 60_000, "fin": base - m * 60_000 + 5000} for m in (5, 40)
    ]
    p.route("**/api/historico/eventos*", eventos)
    p.route(
        "**/api/historico/huecos*",
        lambda r: r.fulfill(json=comun | {"huecos": huecos, "recortados": True}),
    )
    p.route(
        "**/api/historico/habitaciones",
        lambda r: r.fulfill(json=[{"id": 1, "nombre": hostil, "activa": False}]),
    )
    p.goto("/historico")
    filas = p.locator(".dias li")
    expect(filas).to_have_count(3)  # El hueco anterior al tramo cargado aún no se enseña.
    expect(filas.nth(0)).to_contain_text("En curso")
    expect(filas.nth(0)).to_contain_text(hostil)
    expect(filas.nth(1)).to_contain_text("Sin datos")
    expect(filas.nth(2)).to_contain_text("Cortado: el sensor dejó de dar datos")
    expect(p.get_by_text("solo se muestran los más recientes")).to_be_visible()
    p.get_by_role("button", name="Ver más").click()
    expect(filas).to_have_count(6)
    expect(filas.nth(3)).to_contain_text("no se sabe cuándo terminó")
    expect(filas.nth(3)).to_contain_text("Empezó antes de esta hora")
    expect(filas.nth(5)).to_contain_text("Sin asignar")
    expect(p.get_by_role("button", name="Ver más")).to_have_count(0)
    # La segunda parte se pide con el mismo periodo que la primera.
    assert f"desde={comun['desde']}" in pedidos[1] and f"hasta={base}" in pedidos[1]
    expect(p.locator("main img")).to_have_count(0)
    v.foto("historico-senales")
    v.correcta()
