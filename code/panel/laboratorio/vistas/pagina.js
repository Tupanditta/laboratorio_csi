// De la señal a la conclusión, en directo (CU-15).

import { pedir, repetir, seguir } from "../comun/api.js";
import { avisoDeCorte, cargando, noDisponible, nota, titulo, vacio } from "../comun/avisos.js";
import { boton, campo, direccion, h, icono, selector } from "../comun/dom.js";
import { estilos } from "../comun/estilos.js";
import { cargarEstilosDeGraficas, crearEtapas, ESPECTRE, nombreAlgoritmo, pasoFinal } from "../comun/etapas.js";
import { avisoDeGrabacion } from "../comun/grabacion.js";
import { Serie } from "../comun/graficas.js";
import { duracion, Reloj } from "../comun/tiempo.js";

const VENTANA_S = 30;
const PARADA_MS = 3000;
const PROPIO = "movimiento";

export async function montar(contenido) {
  await Promise.all([estilos("laboratorio/laboratorio.css"), cargarEstilosDeGraficas()]);
  const url = new URLSearchParams(location.search);
  const avisos = h("div", { class: "fila" });
  const controles = h("div", { class: "tarjeta controles" });
  const sinBroker = nota("No llega nada de los sensores: el broker no funciona.", { clase: "fallo", dibujo: "fallo", role: "status", hidden: true });
  const cuerpo = h("div", { class: "pila" }, cargando());
  const [corte, alCambiarConexion] = avisoDeCorte(cuerpo);
  contenido.append(
    titulo("Laboratorio", "Cómo se pasa, en directo, de la señal wifi a la conclusión.", avisos),
    avisoDeGrabacion(),
    h("div", { class: "pila" }, controles, sinBroker, corte, cuerpo),
  );
  controles.hidden = true;

  const nombres = new Map(); // Los que se les dieron en Configuración. Si no se pueden leer, basta el identificador.
  await pedir("/api/configuracion").then((casa) => casa.sensores.forEach((s) => nombres.set(s.id, s.nombre)), () => {});
  const titular = (id) => (nombres.has(id) ? `${nombres.get(id)} (${id})` : id);

  let sensor = null;
  let algoritmo = null;
  let ficha = { estado: null, algoritmos: {} };
  let parar = null;
  let pausado = false;
  let vista = null; // Todo lo recibido del sensor y el algoritmo elegidos.
  let etapas = null;
  const reloj = new Reloj();

  const elegirSensor = selector([], null, { onchange: () => abrir(elegirSensor.value) });
  const elegirAlgoritmo = selector([], null, { onchange: () => elegir(elegirAlgoritmo.value) });
  const pausar = boton("Pausar", {
    clase: "pausar", icono: "pausa",
    onclick: () => {
      pausado = !pausado;
      pausar.replaceChildren(icono(pausado ? "seguir" : "pausa"), pausado ? "Reanudar" : "Pausar");
      if (!pausado) pintar();
    },
  });
  const grabar = h("a", { class: "boton principal" }, icono("grabar"), "Grabar sesión");
  controles.append(campo("Sensor", elegirSensor), campo("Algoritmo", elegirAlgoritmo), pausar, grabar);

  function rellenar(lista, opciones, elegido) {
    const clave = JSON.stringify(opciones);
    if (lista.dataset.opciones !== clave) {
      lista.dataset.opciones = clave;
      lista.replaceChildren(...opciones.map(([valor, texto]) => h("option", { value: valor }, texto)));
    }
    lista.value = elegido ?? "";
  }

  function abrir(id) {
    parar?.();
    sensor = id;
    algoritmo = null;
    ficha = { estado: null, algoritmos: {} };
    direccion({ sensor: id });
    grabar.href = `/sesiones?nueva=1&sensor=${encodeURIComponent(id)}`;
    empezarVista();
    cuerpo.replaceChildren(cargando());
    parar = seguir(`/api/laboratorio/${encodeURIComponent(id)}/vivo`, { sensor: alCambiarFicha, datos: recibir }, alCambiarConexion);
  }

  function alCambiarFicha(nueva) {
    ficha = nueva;
    const publicados = Object.keys(ficha.algoritmos).sort();
    rellenar(elegirAlgoritmo, publicados.length ? publicados.map((n) => [n, nombreAlgoritmo(n)]) : [["", "Ninguno todavía"]], algoritmo);
    elegirAlgoritmo.disabled = !publicados.length;
    if (algoritmo === null || !publicados.includes(algoritmo)) {
      const pedido = url.get("algoritmo");
      elegir(publicados.includes(pedido) ? pedido : (publicados.find((n) => n !== ESPECTRE) ?? publicados[0] ?? null));
    }
  }

  function elegir(nombre) {
    algoritmo = nombre;
    elegirAlgoritmo.value = nombre ?? "";
    if (nombre) direccion({ algoritmo: nombre });
    avisos.replaceChildren(
      ...[
        sensor.startsWith("sim-") && h("span", { class: "insignia" }, icono("simulado"), "Sensor simulado"),
        nombre === PROPIO && h("span", { class: "insignia discreta" }, icono("laboratorio"), "Experimental"),
      ].filter(Boolean),
    );
    empezarVista();
  }

  function empezarVista() {
    vista = { rssi: new Serie(), lecturas: new Serie(2), decision: new Serie(2), pasos: new Map(), csi: null, traza: null, lectura: null, ultimos: {} };
  }

  function recibir(datos) {
    if (pausado) return;
    reloj.poner(datos.hora);
    sinBroker.hidden = datos.broker;
    vista.ultimos = datos.ultimos;
    for (const lote of datos.csi) {
      vista.rssi.anadir(lote.instante / 1000, [lote.rssi], { secuencia: lote.secuencia });
      vista.csi = lote;
    }
    for (const lectura of datos.lecturas) {
      vista.lecturas.anadir(lectura.instante / 1000, [lectura.puntuacion, lectura.umbral], { secuencia: lectura.secuencia });
      vista.lectura = lectura;
    }
    const umbral = ficha.algoritmos[algoritmo]?.parametros.umbral;
    for (const traza of datos.trazas) {
      if (traza.algoritmo !== algoritmo) continue;
      const final = pasoFinal(traza.pasos);
      for (const { nombre, valor } of traza.pasos) {
        if (Array.isArray(valor)) continue;
        if (!vista.pasos.has(nombre)) vista.pasos.set(nombre, new Serie());
        vista.pasos.get(nombre).anadir(traza.instante / 1000, [valor]);
        if (nombre === final) vista.decision.anadir(traza.instante / 1000, [valor, umbral]);
      }
      vista.traza = traza;
    }
    const limite = datos.hora / 1000 - VENTANA_S - 1;
    for (const serie of [vista.rssi, vista.lecturas, vista.decision, ...vista.pasos.values()]) serie.recortar(limite);
    pintar();
  }

  const parada = (clave) => {
    const ultimo = vista.ultimos[clave];
    if (ultimo === undefined) return "Todavía no ha llegado ningún dato";
    const hace = reloj.ahora - ultimo;
    return hace > PARADA_MS ? `Sin datos nuevos desde hace ${duracion(hace)}` : null;
  };

  let pendiente = false;
  function pintar() {
    if (pendiente) return;
    pendiente = true;
    requestAnimationFrame(() => {
      pendiente = false;
      if (pausado) return;
      const estado = algoritmo === ESPECTRE ? deEspectre() : delPropio();
      estado.rango = [reloj.ahora / 1000 - VENTANA_S, reloj.ahora / 1000];
      etapas ??= crearEtapas({
        marcas: (a, b) => [a, a + 10, a + 20, b],
        ejeX: (x) => haceSegundos(x), enX: (x) => `hace ${Math.max(0, reloj.ahora / 1000 - x).toFixed(1).replace(".", ",")} s`,
      });
      if (cuerpo.firstChild !== etapas.nodo) cuerpo.replaceChildren(etapas.nodo);
      etapas.poner(estado);
    });
  }
  const haceSegundos = (x) => {
    const s = Math.round(reloj.ahora / 1000 - x);
    return s <= 0 ? "ahora" : `−${s} s`;
  };
  const desde = (instante) => (instante ? `desde hace ${duracion(reloj.ahora - instante)}` : null);

  function deEspectre() {
    const { estado } = ficha;
    const movimiento = vista.lectura?.movimiento ?? null;
    let conclusion = movimiento === null ? null : movimiento ? "movimiento" : "sin_movimiento";
    let cuando = null;
    if (estado && !estado.conectado) [conclusion, cuando] = ["sin_datos", estado.instante];
    else if (estado?.calibrando) [conclusion, cuando] = ["calibrando", estado.instante];
    else if (estado && estado.movimiento === movimiento) cuando = estado.instante;
    return {
      algoritmo, pasos: [], parametros: ficha.algoritmos[algoritmo]?.parametros, conclusion, desde: desde(cuando),
      lecturas: vista.lecturas.datos, decision: vista.lecturas.datos, paradas: { lectura: parada("lectura") },
    };
  }
  function delPropio() {
    const { traza } = vista;
    const config = ficha.algoritmos[algoritmo];
    const valores = new Map(traza?.pasos.map((p) => [p.nombre, p.valor]));
    // Hasta que llega el primer resultado no se sabe qué pasos tienen un valor por subportadora.
    const pasos = traza ? (config?.pasos ?? []).map((p) => ({ ...p, valor: valores.get(p.nombre) ?? null, serie: vista.pasos.get(p.nombre)?.datos })) : [];
    return {
      algoritmo, pasos, parametros: config?.parametros, conclusion: traza?.conclusion ?? null, desde: desde(traza?.desde),
      rssi: vista.rssi.datos, csi: vista.csi, decision: vista.decision.datos,
      paradas: { lectura: parada("csi"), traza: parada(`traza:${algoritmo}`) },
    };
  }

  repetir(async () => {
    try {
      const { sensores } = await pedir("/api/laboratorio");
      if (!sensores.length) {
        controles.hidden = true;
        cuerpo.replaceChildren(vacio("Todavía no ha llegado ningún dato. Conecta un sensor o arranca el simulador, y aparecerá aquí solo.", null, "sensor"));
        return;
      }
      controles.hidden = false;
      if (sensor === null) {
        const vivos = sensores.filter((s) => s.estado?.conectado !== false);
        const pedido = sensores.find((s) => s.id === url.get("sensor"));
        const conPropio = vivos.find((s) => Object.keys(s.algoritmos).some((n) => n !== ESPECTRE));
        const elegido = (pedido ?? conPropio ?? vivos[0] ?? sensores[0]).id;
        sensor = elegido;
      }
      const opciones = sensores.map((s) => [s.id, `${titular(s.id)}${s.estado?.conectado === false ? " · sin conexión" : ""}`]);
      if (!sensores.some((s) => s.id === sensor)) opciones.push([sensor, sensor]);
      rellenar(elegirSensor, opciones, sensor);
      if (!parar) abrir(sensor);
    } catch (error) {
      if (sensor === null) cuerpo.replaceChildren(noDisponible(() => location.reload(), error.codigo === 503 ? "No disponible" : error.message));
    }
  }, 5000);
  // Si no llega nada, hay que ir diciendo desde cuándo.
  setInterval(() => sensor !== null && etapas && !document.hidden && pintar(), 1000);
}
