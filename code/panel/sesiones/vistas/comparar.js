import { pedir } from "../comun/api.js";
import { cargando, etiqueta, noDisponible, nota, titulo, vacio } from "../comun/avisos.js";
import { campo, h, selector } from "../comun/dom.js";
import { nombreAlgoritmo } from "../comun/etapas.js";
import { grafica, numero } from "../comun/graficas.js";
import { cronometro, fechaHora } from "../comun/tiempo.js";
import { cuantoDuro, estadoSesion, MODOS, RAIZ, volver } from "./comun.js";
import { analisisDe, cargarLinea, preparar } from "./linea.js";

const CAMPOS = { habitacion: "Habitación", antena: "Antena", modo: "Modo", distancia_m: "Distancia al router" };

export async function mostrar(contenido, url) {
  const cuerpo = h("div", { class: "pila" }, cargando());
  contenido.append(volver(), titulo("Comparar sesiones", "Las dos empiezan en el mismo punto y usan la misma escala."), cuerpo);

  async function cargar() {
    let datos;
    try {
      datos = await pedir(`${RAIZ}/comparar`, { consulta: { a: url.get("a"), b: url.get("b") } });
    } catch (error) {
      const falta = error.codigo === 404 || error.codigo === 422;
      return cuerpo.replaceChildren(falta ? vacio("Alguna de las dos sesiones no existe.", null, "sesiones") : noDisponible(cargar, error.codigo === 503 ? "No disponible" : error.message));
    }
    const zona = h("div", { class: "pila" }, cargando());
    cuerpo.replaceChildren(
      diferencias(datos),
      ...(datos.escalas_distintas ? [nota("Las versiones de los algoritmos son distintas: sus puntuaciones pueden no ser comparables.", { clase: "discreta" })] : []),
      zona,
    );
    await dibujar(datos, zona);
  }
  await cargar();
}

function diferencias({ a, b, etiquetas, sensores, algoritmos }) {
  const valor = (campoSensor, v) => {
    if (v === null) return "—";
    if (campoSensor === "modo") return MODOS.find(([m]) => m === v)?.[1] ?? v;
    return campoSensor === "distancia_m" ? `${numero(v)} m` : v;
  };
  const lista = (nombres) => (nombres.length ? nombres.join(", ") : "—");
  const config = (lados) => (lados.length ? lados.map(({ version, parametros }) => `versión ${version}, umbral ${numero(parametros.umbral)}`).join("; ") : "—");
  const otros = (lados, resto) => JSON.stringify(lados.map((l) => ({ ...l.parametros, umbral: 0 }))) !== JSON.stringify(resto.map((l) => ({ ...l.parametros, umbral: 0 })));
  const filas = [
    (etiquetas.solo_a.length || etiquetas.solo_b.length) && ["Etiquetas", lista(etiquetas.solo_a), lista(etiquetas.solo_b)],
    (sensores.solo_a.length || sensores.solo_b.length) && ["Sensores", lista(sensores.solo_a), lista(sensores.solo_b)],
    ...sensores.cambios.map((c) => [`${CAMPOS[c.campo]} de ${c.sensor}`, valor(c.campo, c.a), valor(c.campo, c.b)]),
    ...algoritmos.map((x) => [`${nombreAlgoritmo(x.algoritmo)}${x.a.length && x.b.length && otros(x.a, x.b) ? " (cambian otros parámetros)" : ""}`, config(x.a), config(x.b)]),
  ].filter(Boolean);
  return h("section", { class: "tarjeta formulario" },
    h("h2", {}, "Diferencias"),
    filas.length
      ? h("table", { class: "diferencias" },
          h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Qué cambia"), h("th", { scope: "col" }, a.nombre), h("th", { scope: "col" }, b.nombre))),
          h("tbody", {}, filas.map(([que, x, y]) => h("tr", {}, h("th", { scope: "row" }, que), h("td", {}, x), h("td", {}, y)))))
      : h("p", {}, "Tienen las mismas etiquetas, sensores y algoritmos."));
}

async function dibujar({ a, b }, zona) {
  const lados = [a, b].map((sesion) => {
    const opciones = sesion.sensores.flatMap((s) => analisisDe(sesion, s).filter(([algoritmo]) => algoritmo).map(([algoritmo, nombre]) => [`${s.id} ${algoritmo}`, `${s.id} · ${nombre}`]));
    return { sesion, opciones, lineas: new Map() };
  });
  if (lados.some((l) => !l.opciones.length)) return zona.replaceChildren(vacio("Alguna de las dos sesiones no tiene datos que comparar.", null, "sin_datos"));
  // De entrada, lo mismo en las dos: preferiblemente un algoritmo propio.
  const comunes = lados[0].opciones.map(([v]) => v).filter((v) => lados[1].opciones.some(([w]) => w === v));
  const inicial = comunes.find((v) => !v.endsWith(" espectre")) ?? comunes[0];
  for (const lado of lados) {
    lado.elegir = selector(lado.opciones, inicial ?? lado.opciones[0][0], { onchange: () => pintar() });
    lado.grafica = grafica({
      nombre: `valor final y umbral de ${lado.sesion.nombre}`, ejeX: (x) => cronometro(x * 1000), enX: (x) => `a los ${cronometro(x * 1000)}`, alto: 200,
      series: [{ nombre: "Valor final", tipo: "primera" }, { nombre: "Umbral", tipo: "umbral" }],
    });
    lado.nodo = h("section", { class: "tarjeta etapa" },
      h("header", {},
        h("div", {}, h("h2", {}, lado.sesion.nombre), h("p", { class: "tenue" }, `${fechaHora(lado.sesion.inicio)} · ${cuantoDuro(lado.sesion)}`)),
        h("div", {}, estadoSesion(lado.sesion.estado))),
      h("div", { class: "fila" }, lado.sesion.etiquetas.map((e) => etiqueta(e.nombre))),
      campo("Sensor y algoritmo", lado.elegir),
      h("div", { class: "lienzo-marco" }, lado.grafica.nodo),
      h("p", { class: "lectura" }, h("span", {}, h("i", { class: "muestra banda" }), "Tramos en los que concluyó que había movimiento")));
  }
  async function pintar() {
    try {
      for (const lado of lados) {
        const [sensor, algoritmo] = lado.elegir.value.split(" ");
        if (!lado.lineas.has(sensor)) lado.lineas.set(sensor, await cargarLinea(lado.sesion, sensor));
        lado.series = preparar(lado.sesion, lado.lineas.get(sensor), algoritmo);
      }
    } catch (error) {
      return zona.replaceChildren(noDisponible(pintar, error.message));
    }
    const largo = Math.max(...lados.map(({ sesion }) => ((sesion.fin ?? sesion.inicio) - sesion.inicio) / 1000), 1);
    let alto = 0;
    for (const { series } of lados) {
      for (const columna of series.decision.datos.slice(1)) for (const v of columna) if (v > alto) alto = v;
    }
    for (const lado of lados) {
      lado.grafica.poner(lado.series.decision.datos, { rango: [0, largo], rangoY: [0, alto * 1.08 || 1], bandas: lado.series.bandas });
    }
    if (zona.firstChild !== lados[0].nodo) zona.replaceChildren(...lados.map((l) => l.nodo));
  }
  await pintar();
}
