// Carpetas: agrupan sesiones, y una sesión puede estar en varias a la vez.

import { pedir } from "../comun/api.js";
import { avisar, confirmar, formulario } from "../comun/avisos.js";
import { campo, h, icono } from "../comun/dom.js";
import { RAIZ } from "./comun.js";

const CARPETAS = `${RAIZ}/carpetas`;
const AYUDA = "Por ejemplo: «Pruebas de antena». Nunca el nombre de una persona.";

export const leerCarpetas = () => pedir(CARPETAS);
const crear = (nombre) => pedir(CARPETAS, { metodo: "POST", datos: { nombre } });
const campoNombre = (texto, valor = "") => campo(texto, h("input", { maxlength: 60, autocomplete: "off", value: valor }), AYUDA);

/** Pide un nombre y crea la carpeta, o le cambia el nombre. Devuelve su número, o nada si se cancela. */
export function editarCarpeta(carpeta) {
  const nombre = campoNombre("Nombre", carpeta?.nombre);
  return formulario(carpeta ? "Cambiar el nombre" : "Nueva carpeta", nombre, "Guardar", "Guardando…", async () => {
    const valor = nombre.entrada.value.trim();
    if (!valor) return nombre.senalar("Escribe un nombre"), false;
    if (!carpeta) return (await crear(valor)).id;
    await pedir(`${CARPETAS}/${carpeta.id}`, { metodo: "PUT", datos: { nombre: valor } });
    return carpeta.id;
  });
}

export const eliminarCarpeta = (carpeta) =>
  confirmar(
    `¿Eliminar la carpeta «${carpeta.nombre}»?`,
    carpeta.sesiones ? "Solo se elimina la carpeta: las sesiones que contiene se conservan." : "La carpeta no contiene ninguna sesión.",
    "Eliminar", "Eliminando…", () => pedir(`${CARPETAS}/${carpeta.id}`, { metodo: "DELETE" }),
  );

/** Casillas para elegir carpetas. `marcadas(id)`: true, false o "algunas". */
export function casillas(carpetas, marcadas) {
  const filas = carpetas.map((carpeta) => {
    const antes = marcadas(carpeta.id);
    const casilla = h("input", { type: "checkbox", checked: antes === true });
    casilla.indeterminate = antes === "algunas";
    return { carpeta, casilla, antes, nodo: h("label", { class: "marca-carpeta" }, casilla, h("span", {}, carpeta.nombre)) };
  });
  return { filas, nodo: h("div", { class: "casillas" }, filas.map((f) => f.nodo)) };
}

/** Elige en qué carpetas están esas sesiones. Devuelve si ha cambiado algo. */
export async function organizar(sesiones) {
  let carpetas;
  try {
    ({ carpetas } = await leerCarpetas());
  } catch (error) {
    return avisar(error.message), false;
  }
  const dentro = (id) => {
    const cuantas = sesiones.filter((s) => s.carpetas.some((c) => c.id === id)).length;
    return cuantas === 0 ? false : cuantas === sesiones.length ? true : "algunas";
  };
  const { filas, nodo } = casillas(carpetas, dentro);
  const nueva = campoNombre(carpetas.length ? "O en una carpeta nueva" : "Nombre de la carpeta nueva");
  let creada = null; // Si falla lo siguiente, no hay que crearla otra vez.
  const que = sesiones.length === 1 ? `«${sesiones[0].nombre}»` : `${sesiones.length} sesiones`;
  const hecho = await formulario(`Carpetas de ${que}`, [carpetas.length > 0 && h("fieldset", { class: "campo" }, h("legend", {}, "Puedes elegir varias"), nodo), nueva].filter(Boolean), "Guardar", "Guardando…", async () => {
    // Las que siguen a medias no se tocan.
    const cambiadas = filas.filter((f) => !f.casilla.indeterminate && f.casilla.checked !== f.antes);
    const anadir = cambiadas.filter((f) => f.casilla.checked).map((f) => f.carpeta.id);
    const quitar = cambiadas.filter((f) => !f.casilla.checked).map((f) => f.carpeta.id);
    const nombre = nueva.entrada.value.trim();
    if (nombre && creada?.nombre !== nombre) creada = { nombre, id: (await crear(nombre)).id };
    if (nombre) anadir.push(creada.id);
    if (!anadir.length && !quitar.length) return "igual";
    await pedir(`${CARPETAS}/organizar`, { metodo: "POST", datos: { sesiones: sesiones.map((s) => s.id), anadir, quitar } });
  });
  if (hecho === true) avisar("Carpetas guardadas");
  return hecho === true || creada !== null;
}

/** Las carpetas de una sesión, como enlaces. */
export const enlaces = (carpetas) =>
  carpetas.map((c) => h("a", { class: "insignia en-carpeta", href: `/sesiones?carpeta=${c.id}` }, icono("carpeta"), c.nombre));
