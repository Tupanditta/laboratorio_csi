// Crea los elementos de la página. Todo lo que recibe se escribe como texto, nunca como HTML.

const SVG = "http://www.w3.org/2000/svg";

export function h(etiqueta, atributos = {}, ...hijos) {
  const nodo = document.createElement(etiqueta);
  for (const [nombre, valor] of Object.entries(atributos)) {
    if (valor === null || valor === undefined || valor === false) continue;
    if (nombre.startsWith("on")) nodo.addEventListener(nombre.slice(2), valor);
    else if (nombre === "value") nodo.value = valor;
    else nodo.setAttribute(nombre, valor === true ? "" : valor);
  }
  nodo.append(...hijos.flat(2).filter((hijo) => hijo !== null && hijo !== undefined && hijo !== false));
  return nodo;
}

export function icono(nombre) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("class", "icono");
  svg.setAttribute("aria-hidden", "true");
  const uso = document.createElementNS(SVG, "use");
  uso.setAttribute("href", `/recursos/comun/iconos.svg#${nombre}`);
  svg.append(uso);
  return svg;
}

export function boton(texto, { icono: nombre, clase = "", ...atributos } = {}) {
  return h("button", { type: "button", class: `boton ${clase}`.trim(), ...atributos }, nombre && icono(nombre), texto);
}

/** Cambia un texto solo si es distinto, para no molestar a quien lo está leyendo o seleccionando. */
export function escribir(nodo, texto) {
  if (nodo.textContent !== texto) nodo.textContent = texto;
}

let siguiente = 0;
export const nuevoId = () => `c${++siguiente}`;

/** Un campo con su nombre, su ayuda y el sitio para su error. */
export function campo(nombre, entrada, ayuda) {
  entrada.id ||= nuevoId();
  entrada.classList.add("entrada");
  const error = h("p", { class: "mal", id: `${entrada.id}-mal`, hidden: true });
  const textoAyuda = ayuda && h("p", { class: "ayuda", id: `${entrada.id}-ayuda` }, ayuda);
  entrada.setAttribute("aria-describedby", `${textoAyuda ? `${textoAyuda.id} ` : ""}${error.id}`);
  const nodo = h("div", { class: "campo" }, h("label", { for: entrada.id }, nombre), entrada, textoAyuda, error);
  entrada.addEventListener("input", () => nodo.senalar(null));
  nodo.entrada = entrada;
  nodo.senalar = (texto) => {
    error.hidden = !texto;
    error.textContent = texto ?? "";
    entrada.setAttribute("aria-invalid", texto ? "true" : "false");
    if (texto) entrada.focus();
  };
  return nodo;
}

/** Un desplegable. `opciones`: [valor, texto] y, si se quiere, los de cada grupo. */
export function selector(opciones, elegido, atributos = {}) {
  const nodo = h(
    "select",
    atributos,
    opciones.map(([valor, texto]) => h("option", { value: valor }, texto)),
  );
  nodo.value = elegido ?? "";
  if (nodo.selectedIndex < 0) nodo.selectedIndex = 0;
  return nodo;
}

/** Lo elegido queda en la dirección, para recargar, volver atrás o guardarlo en favoritos. */
export function direccion(cambios, { nueva = false } = {}) {
  const url = new URL(location.href);
  for (const [nombre, valor] of Object.entries(cambios)) {
    url.searchParams.delete(nombre);
    for (const uno of [valor].flat()) {
      if (uno !== null && uno !== undefined && uno !== "") url.searchParams.append(nombre, uno);
    }
  }
  if (url.href !== location.href) history[nueva ? "pushState" : "replaceState"](null, "", url);
}
