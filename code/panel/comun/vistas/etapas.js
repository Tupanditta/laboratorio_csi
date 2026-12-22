// Las cuatro etapas, de la señal a la conclusión. Se ven igual en directo y en una sesión.
//
// Los pasos, sus nombres, sus explicaciones y sus valores son los que publica el algoritmo:
// uno nuevo aparece sin cambiar nada aquí (RES-27).

import { insignia } from "./avisos.js";
import { escribir, h, icono } from "./dom.js";
import { grafica, numero } from "./graficas.js";
import { estilos } from "./estilos.js";

export const ESPECTRE = "espectre";
const ALGORITMOS = { espectre: "ESPectre", movimiento: "Movimiento (propio)" };
export const nombreAlgoritmo = (nombre) => ALGORITMOS[nombre] ?? legible(nombre);

const TILDES = { normalizacion: "Normalización", paquetes_minimos: "Paquetes mínimos", variacion: "Variación", decision: "Decisión" };
function legible(nombre) {
  const texto = TILDES[nombre] ?? nombre.replaceAll("_", " ");
  return texto[0].toUpperCase() + texto.slice(1);
}

/** El valor que se compara con el umbral: `resumen`, o el último paso de un solo valor. */
export function pasoFinal(pasos) {
  const sueltos = pasos.filter((p) => !Array.isArray(p.valor));
  return (sueltos.find((p) => p.nombre === "resumen") ?? sueltos.at(-1))?.nombre;
}

export const cargarEstilosDeGraficas = () => estilos("comun/uplot/uPlot.css");

const enSubportadora = (x) => `en la subportadora ${x}`;
/** Se lee la subportadora central que lleve señal: siempre hay algunas sin usar. */
function central([xs, ...columnas]) {
  const medio = Math.floor(xs.length / 2);
  for (let i = 0; i < xs.length; i++) {
    const j = medio + (i % 2 ? (i + 1) / 2 : -i / 2);
    if (columnas.some((ys) => ys[j])) return j;
  }
  return -1;
}
const indices = (valores) => valores.map((_, i) => i);

/**
 * `ejeX` y `enX` escriben un instante; `alElegir(x)` avisa al pulsar en una gráfica en el tiempo.
 * `poner(estado)` pinta lo que se le da:
 *   algoritmo, parametros, pasos: [{nombre, explicacion, valor, serie}], csi: {rssi, real, imaginaria},
 *   rssi (serie), lecturas (serie: puntuación y umbral), decision (serie: valor y umbral),
 *   conclusion, desde (texto), paradas: {lectura, traza}, rango, marca, bandas.
 */
export function crearEtapas({ ejeX, enX, marcas, alElegir }) {
  const nodo = h("div", { class: "pila" });
  let forma = null;
  let graficas = {};
  let partes = {};

  const enTiempo = (nombre, series, opciones) => grafica({ nombre, series, ejeX, enX, marcas, alElegir, ...opciones });
  const marco = (g) => h("div", { class: "lienzo-marco" }, g.nodo);
  function etapa(numeroEtapa, nombre, explicacion, clave, ...cuerpo) {
    const parada = h("p", { class: "insignia sola discreta", hidden: true });
    partes.paradas.push([clave, parada]);
    return h(
      "section",
      { class: "tarjeta etapa" },
      h("header", {}, h("div", {}, h("h2", {}, `${numeroEtapa}. ${nombre}`), h("p", { class: "tenue" }, explicacion)), h("div", {}, parada)),
      ...cuerpo,
    );
  }

  function construir(estado) {
    for (const g of Object.values(graficas)) g.destruir();
    graficas = {};
    partes = { paradas: [] };
    const espectre = estado.algoritmo === ESPECTRE;
    const secciones = [];

    if (espectre) {
      graficas.puntuacion = enTiempo("puntuación", [{ nombre: "Puntuación", tipo: "primera" }], { desdeCero: true });
      secciones.push(etapa(1, "Lectura", "La puntuación que envía la placa: cuánto está cambiando la señal wifi.", "lectura", marco(graficas.puntuacion)));
      secciones.push(etapa(2, "Análisis", "Cómo se obtiene la puntuación a partir de la señal.", null,
        h("div", { class: "nota" }, icono("placa"), h("p", {}, "Este análisis se hace dentro de la placa y no se puede ver."))));
    } else {
      graficas.csi = grafica({
        nombre: "partes real e imaginaria de cada subportadora", ejeX: String, enX: enSubportadora, reposo: central, tramo: 20,
        series: [{ nombre: "Real", tipo: "primera" }, { nombre: "Imaginaria", tipo: "segunda" }],
      });
      partes.ilegible = h("p", { class: "mal", hidden: true });
      if (estado.rssi) graficas.rssi = enTiempo("potencia", [{ nombre: "Potencia (dBm)", tipo: "primera" }], { tramo: 10 });
      else partes.rssi = h("span", { class: "numero" }, "—");
      secciones.push(
        etapa(1, "Lectura", "Lo que llega de la placa: la potencia y, para cada subportadora, las dos partes de la señal en el último paquete.", "lectura",
          partes.ilegible,
          partes.rssi && h("p", {}, "Potencia: ", partes.rssi),
          h("div", { class: graficas.rssi ? "dos-graficas" : "" }, graficas.rssi && marco(graficas.rssi), marco(graficas.csi))),
      );
      partes.pasos = estado.pasos.map((paso, i) => {
        const varios = Array.isArray(paso.valor);
        const g = varios
          ? grafica({ nombre: legible(paso.nombre), alto: 130, desdeCero: true, ejeX: String, enX: enSubportadora, reposo: central, series: [{ nombre: "Valor", tipo: "primera" }] })
          : enTiempo(legible(paso.nombre), [{ nombre: "Valor", tipo: "primera" }], { alto: 130, desdeCero: true });
        graficas[`paso ${paso.nombre}`] = g;
        return h("li", { class: "lienzo-marco" }, h("h3", {}, `${i + 1}. ${legible(paso.nombre)}`), h("p", { class: "ayuda" }, paso.explicacion), g.nodo);
      });
      secciones.push(
        etapa(2, "Análisis", "Los pasos que da el algoritmo, en orden, con el resultado de cada uno.", "traza",
          partes.pasos.length ? h("ol", { class: "pasos" }, partes.pasos) : h("p", { class: "tenue" }, "Todavía no hay ningún resultado de este algoritmo.")),
      );
    }

    graficas.decision = enTiempo("valor final y umbral",
      [{ nombre: espectre ? "Puntuación" : "Valor final", tipo: "primera" }, { nombre: "Umbral", tipo: "umbral" }], { desdeCero: true, alto: 200 });
    partes.parametros = h("dl", { class: "parametros" });
    secciones.push(
      etapa(3, "Decisión", "Por encima del umbral hay movimiento; por debajo, no.", espectre ? "lectura" : "traza", marco(graficas.decision),
        estado.bandas && h("p", { class: "lectura" }, h("span", {}, h("i", { class: "muestra banda" }), "Tramos en los que concluyó que había movimiento")),
        partes.parametros),
    );
    partes.conclusion = h("span");
    partes.desde = h("span", { class: "tenue tiempo" });
    secciones.push(
      etapa(4, "Conclusión", "El resultado del algoritmo y desde cuándo se mantiene.", espectre ? "lectura" : "traza",
        h("div", { class: "conclusion" }, partes.conclusion, partes.desde)),
    );
    nodo.replaceChildren(...secciones);
  }

  function poner(estado) {
    const nueva = JSON.stringify([
      estado.algoritmo, Boolean(estado.rssi), Boolean(estado.bandas), estado.pasos.map((p) => [p.nombre, p.explicacion, Array.isArray(p.valor)]),
    ]);
    if (nueva !== forma) {
      construir(estado);
      forma = nueva;
    }
    const enElTiempo = { rango: estado.rango, marca: estado.marca };
    if (estado.algoritmo === ESPECTRE) graficas.puntuacion.poner(estado.lecturas.slice(0, 2), enElTiempo);
    else {
      graficas.rssi?.poner(estado.rssi, enElTiempo);
      const csi = estado.csi ?? { rssi: null, real: [], imaginaria: [] };
      if (partes.rssi) escribir(partes.rssi, csi.rssi === null ? "—" : `${numero(csi.rssi)} dBm`);
      graficas.csi.poner([indices(csi.real), csi.real, csi.imaginaria]);
      partes.ilegible.hidden = !estado.ilegible;
      if (estado.ilegible) escribir(partes.ilegible, `No se puede leer la señal de este instante: ${estado.ilegible}`);
      for (const paso of estado.pasos) {
        const g = graficas[`paso ${paso.nombre}`];
        if (Array.isArray(paso.valor)) g.poner([indices(paso.valor), paso.valor]);
        else g.poner(paso.serie ?? [[], []], enElTiempo);
      }
    }
    graficas.decision.poner(estado.decision, { ...enElTiempo, bandas: estado.bandas ?? [] });
    const parametros = Object.entries(estado.parametros ?? {}).filter(([nombre]) => nombre !== "umbral");
    const texto = JSON.stringify(parametros);
    if (partes.parametros.dataset.texto !== texto) {
      partes.parametros.dataset.texto = texto;
      partes.parametros.replaceChildren(
        ...parametros.map(([nombre, valor]) => h("div", {}, h("dt", {}, legible(nombre)), h("dd", { class: "numero" }, typeof valor === "number" ? numero(valor) : String(valor)))),
      );
    }
    if (partes.conclusion.dataset.valor !== String(estado.conclusion)) {
      partes.conclusion.dataset.valor = String(estado.conclusion);
      partes.conclusion.replaceChildren(estado.conclusion ? insignia(estado.conclusion, "grande") : "Todavía no hay resultado");
    }
    escribir(partes.desde, estado.desde ?? "");
    for (const [clave, aviso] of partes.paradas) {
      const motivo = clave && estado.paradas?.[clave];
      aviso.hidden = !motivo;
      if (motivo) escribir(aviso, motivo);
    }
  }

  return { nodo, poner };
}
