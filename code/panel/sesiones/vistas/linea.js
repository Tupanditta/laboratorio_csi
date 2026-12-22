// Los datos en el tiempo de un sensor durante una sesión.

import { pedir } from "../comun/api.js";
import { ESPECTRE, nombreAlgoritmo, pasoFinal } from "../comun/etapas.js";
import { Serie } from "../comun/graficas.js";
import { RAIZ } from "./comun.js";

/** Los análisis que tiene un sensor: el de la placa, si envió lecturas, y los algoritmos propios. */
export function analisisDe(sesion, sensor) {
  const lista = sensor.lecturas.recibidos ? [[ESPECTRE, nombreAlgoritmo(ESPECTRE)]] : [];
  // Solo un sensor con la señal en bruto puede tener resultados de los algoritmos propios.
  if (sensor.csi.recibidos) {
    for (const nombre of new Set(sesion.algoritmos.map((a) => a.nombre))) {
      if (nombre !== ESPECTRE) lista.push([nombre, nombreAlgoritmo(nombre)]);
    }
    if (lista.length === 0) lista.push(["", "Sin análisis"]);
  }
  return lista;
}

export async function cargarLinea(sesion, sensor, alAvanzar = () => {}) {
  const datos = { lecturas: [], resultados: [] };
  let desde = 0;
  do {
    const parte = await pedir(`${RAIZ}/${sesion.id}/linea`, { consulta: { sensor, desde } });
    datos.lecturas = datos.lecturas.concat(parte.lecturas);
    datos.resultados = datos.resultados.concat(parte.resultados);
    desde = parte.siguiente;
    alAvanzar(desde);
  } while (desde !== null);
  return datos;
}

/** Las series de un análisis, en segundos desde el inicio de la sesión. */
export function preparar(sesion, linea, algoritmo) {
  const enSesion = (instante) => (instante - sesion.inicio) / 1000;
  const lecturas = new Serie(2);
  const decision = new Serie(2);
  const pasos = new Map();
  const bandas = [];
  const marcar = (x, hay) => {
    const ultima = bandas.at(-1);
    if (hay && ultima && !ultima.cerrada) ultima[1] = x;
    else if (hay) bandas.push([x, x]);
    else if (ultima && !ultima.cerrada) {
      ultima[1] = x;
      ultima.cerrada = true;
    }
  };
  if (algoritmo === ESPECTRE) {
    for (const l of linea.lecturas) {
      const x = enSesion(l.instante);
      lecturas.anadir(x, [l.puntuacion, l.umbral], { secuencia: l.secuencia });
      marcar(x, l.movimiento === true);
    }
    return { lecturas, decision: lecturas, pasos, bandas };
  }
  const umbrales = new Map(sesion.algoritmos.map((a) => [`${a.nombre} ${a.version}`, a.parametros.umbral]));
  for (const r of linea.resultados) {
    if (r.algoritmo !== algoritmo) continue;
    const x = enSesion(r.instante);
    const final = pasoFinal(r.pasos);
    for (const { nombre, valor } of r.pasos) {
      if (!pasos.has(nombre)) pasos.set(nombre, new Serie());
      pasos.get(nombre).anadir(x, [valor]);
      if (nombre === final) decision.anadir(x, [valor, umbrales.get(`${r.algoritmo} ${r.version}`)]);
    }
    marcar(x, r.conclusion === "movimiento");
  }
  return { lecturas, decision, pasos, bandas };
}
