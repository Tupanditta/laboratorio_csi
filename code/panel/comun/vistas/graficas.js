// Gráficas de líneas. Dibujan los valores tal como llegan: aquí no se calcula ninguno (RES-27).

import { h } from "./dom.js";
import uPlot from "./uplot/uPlot.js";

const LETRA = '12px "Spline Sans Mono", monospace';
const COLORES = { primera: "--primary", segunda: "--secondary", umbral: "--secondary" };
const color = (nombre) => getComputedStyle(document.documentElement).getPropertyValue(nombre).trim();

const DE_TIEMPO = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 14400, 28800];

const cifras = new Intl.NumberFormat("es-ES", { maximumSignificantDigits: 4, useGrouping: false });
export const numero = (valor) => (typeof valor === "number" ? cifras.format(valor).replace("-", "−") : "—");

/** Límites redondos: la escala no baila con cada dato. */
function limites(minimo, maximo, { desdeCero, tramo }) {
  if (minimo === null || maximo === null) return [0, tramo ?? 1];
  if (desdeCero) minimo = Math.min(0, minimo);
  let alto = Math.max(maximo - minimo, tramo ?? 0) || Math.abs(maximo) || 1;
  if (maximo - minimo < alto && !desdeCero) minimo -= (alto - (maximo - minimo)) / 2;
  const base = 10 ** Math.floor(Math.log10(alto));
  const paso = [0.2, 0.5, 1, 2].map((n) => n * base).find((p) => alto / p <= 5) ?? 2 * base;
  const abajo = Math.floor(minimo / paso) * paso;
  alto = Math.ceil(Math.max(maximo, minimo + alto) / paso) * paso;
  return [abajo, alto === maximo && maximo !== 0 ? alto + paso : alto];
}

/**
 * series: [{nombre, tipo: "primera" | "segunda" | "umbral"}]
 * ejeX: cómo se escribe un valor horizontal; `enX`: cómo se nombra al señalarlo.
 * marcas(desde, hasta): dónde van las del eje horizontal, si no bastan las automáticas.
 * reposo: qué posición se lee cuando no se señala ninguna. Por defecto, la última.
 * alElegir(x): al pulsar en la gráfica.
 */
export function grafica({ nombre, series, ejeX, enX = ejeX, marcas, alto = 180, desdeCero, tramo, reposo, alElegir }) {
  const valores = series.map(() => h("span", { class: "numero" }, "—"));
  const donde = h("span");
  const lectura = h(
    "p",
    { class: "lectura" },
    series.map((s, i) => h("span", {}, series.length > 1 && h("i", { class: `muestra ${s.tipo}` }), s.nombre, valores[i])),
    donde,
  );
  const lienzo = h("div", { class: "lienzo", role: "img", "aria-label": `Gráfica: ${nombre}` });
  const nodo = h("div", { class: "grafica" }, lectura, lienzo);
  let u = null;
  let datos = [[], ...series.map(() => [])];
  let rango = null;
  let rangoY = null;
  let marca = null;
  let bandas = [];

  /** Lo que se lee sin señalar nada: el instante marcado o, si no lo hay, lo último. */
  const deReposo = (xs) => {
    if (reposo) return reposo(datos);
    if (marca === null) return xs.length - 1;
    const siguiente = xs.findIndex((x) => x > marca);
    return (siguiente < 0 ? xs.length : siguiente) - 1;
  };
  const leer = () => {
    const xs = datos[0];
    const senalado = u?.cursor.idx ?? null;
    let i = senalado ?? deReposo(xs);
    // Tras un hueco puede no haber valor justo ahí: se dice, no se busca otro.
    if (!(i >= 0 && i < xs.length)) i = -1;
    valores.forEach((v, n) => {
      const texto = i < 0 ? "—" : numero(datos[n + 1][i]);
      if (v.textContent !== texto) v.textContent = texto;
    });
    const texto = i < 0 || (senalado === null && !reposo) ? "" : enX(xs[i]);
    if (donde.textContent !== texto) donde.textContent = texto;
  };

  const eje = (extra) => ({
    stroke: () => color("--on-surface-variant"),
    font: LETRA,
    grid: { stroke: () => color("--outline-variant"), width: 1, dash: [3, 4] },
    ticks: { show: false },
    ...extra,
  });
  const crear = (ancho) => {
    u = new uPlot(
      {
        width: ancho,
        height: alto,
        legend: { show: false },
        padding: [8, 22, 0, 0],
        cursor: { y: false, drag: { x: false, y: false }, points: { size: 8 } },
        scales: {
          x: { time: false, range: (_u, a, b) => rango ?? (a === b || a === null ? [0, 1] : [a, b]) },
          y: { range: (_u, a, b) => rangoY ?? limites(a, b, { desdeCero, tramo }) },
        },
        axes: [
          eje({ values: (_u, puestas) => puestas.map(ejeX), splits: marcas && ((_u, _i, a, b) => marcas(a, b)), incs: DE_TIEMPO, size: 28, space: 70, grid: { show: false } }),
          eje({ values: (_u, puestas) => puestas.map(numero), size: 52, space: 34 }),
        ],
        series: [
          {},
          ...series.map((s) => ({
            stroke: () => color(COLORES[s.tipo]),
            width: 2,
            dash: s.tipo === "umbral" ? [6, 5] : undefined,
            points: { show: s.tipo !== "umbral" && undefined, size: 4 },
            spanGaps: false,
          })),
        ],
        hooks: {
          setCursor: [leer],
          drawClear: [
            (g) => {
              const { left, top, width, height } = g.bbox;
              g.ctx.save();
              g.ctx.beginPath();
              g.ctx.rect(left, top, width, height);
              g.ctx.clip();
              g.ctx.fillStyle = color("--primary-container");
              for (const [a, b] of bandas) {
                const x = g.valToPos(a, "x", true);
                g.ctx.fillRect(x, top, Math.max(1, g.valToPos(b, "x", true) - x), height);
              }
              g.ctx.restore();
            },
          ],
          draw: [
            (g) => {
              if (marca === null) return;
              const x = g.valToPos(marca, "x", true);
              const { top, height, left, width } = g.bbox;
              if (x < left - 1 || x > left + width + 1) return;
              g.ctx.fillStyle = color("--on-surface");
              g.ctx.fillRect(Math.round(x) - 1, top, 2, height);
            },
          ],
        },
      },
      datos,
      lienzo,
    );
    if (alElegir) u.over.addEventListener("click", () => u.cursor.left >= 0 && alElegir(u.posToVal(u.cursor.left, "x")));
  };
  const medir = new ResizeObserver(([medida]) => {
    const ancho = Math.floor(medida.contentRect.width);
    if (!ancho) return;
    if (u) u.setSize({ width: ancho, height: alto });
    else crear(ancho);
    leer();
  });
  medir.observe(lienzo);
  // Las letras se miden al dibujar: si llegan después, hay que repetirlo.
  document.fonts?.ready.then(() => u?.redraw(false, true));
  const repintar = () => u?.redraw(false, true);
  addEventListener("tema", repintar);

  return {
    nodo,
    poner(nuevos, opciones = {}) {
      datos = nuevos;
      ({ rango = null, rangoY = null, marca = null, bandas = [] } = opciones);
      u?.setData(datos);
      leer();
    },
    destruir() {
      medir.disconnect();
      removeEventListener("tema", repintar);
      u?.destroy();
    },
  };
}

/** Puntos en el tiempo. Donde se ha perdido algo deja un hueco, para que no se una con una línea. */
export class Serie {
  constructor(cuantas = 1) {
    this.datos = Array.from({ length: cuantas + 1 }, () => []);
    this.secuencia = null;
  }
  get largo() {
    return this.datos[0].length;
  }
  /** `x` en segundos. Con `secuencia`, falta algo si se salta un número; sin ella, si pasa mucho tiempo. */
  anadir(x, valores, { secuencia = null, hueco = 1.5 } = {}) {
    const [xs] = this.datos;
    const ultimo = xs.at(-1);
    if (ultimo !== undefined) {
      if (x < ultimo) x = ultimo; // Los relojes pueden retroceder un poco.
      const falta = secuencia !== null && this.secuencia !== null ? secuencia !== this.secuencia + 1 : x - ultimo > hueco;
      if (falta) this.datos.forEach((columna, i) => columna.push(i ? null : (ultimo + x) / 2));
    }
    this.secuencia = secuencia;
    this.datos.forEach((columna, i) => columna.push(i ? (valores[i - 1] ?? null) : x));
  }
  recortar(desde) {
    const n = this.datos[0].findIndex((x) => x >= desde);
    if (n > 0) for (const columna of this.datos) columna.splice(0, n);
    else if (n < 0) for (const columna of this.datos) columna.length = 0;
  }
}
