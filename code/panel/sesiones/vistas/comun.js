// Lo que comparten las pantallas de sesiones.

import { etiqueta } from "../comun/avisos.js";
import { boton, campo, h, icono, nuevoId } from "../comun/dom.js";
import { cronometro } from "../comun/tiempo.js";

export const RAIZ = "/api/sesiones";
export const MODOS = [["router", "Señal del router"], ["placa_placa", "Entre dos placas"]];
export const ESTADOS = { en_curso: "En curso", completa: "Completa", interrumpida: "Interrumpida" };
export const estadoSesion = (estado) =>
  etiqueta(ESTADOS[estado] ?? estado, { en_curso: "movimiento", interrumpida: "discreta" }[estado]);
export const cuantoDuro = ({ inicio, fin }) => (fin === null ? "Sin terminar" : cronometro(fin - inicio));
export const volver = () => h("a", { class: "volver", href: "/sesiones" }, icono("volver"), "Todas las sesiones");
export const RECUERDA = "Describe la situación, nunca a la persona: ni nombres ni nada que permita reconocerla.";

/** Etiquetas que se añaden y se quitan. Propone las que ya existen de ese tipo. */
export function editorDeEtiquetas(nombre, tipo, conocidas, iniciales, ayuda) {
  const puestas = [...iniciales];
  const fichas = h("div", { class: "filtro" });
  const propuestas = h("datalist", { id: nuevoId() }, conocidas.filter((e) => e.tipo === tipo).map((e) => h("option", { value: e.nombre })));
  const entrada = h("input", { maxlength: 60, autocomplete: "off", list: propuestas.id });
  const nodo = campo(nombre, entrada, ayuda);
  const anadir = () => {
    const texto = entrada.value.trim();
    entrada.value = "";
    if (texto && !puestas.some((p) => p.toLowerCase() === texto.toLowerCase())) puestas.push(texto);
    pintar();
  };
  const pintar = () => {
    fichas.hidden = !puestas.length;
    fichas.replaceChildren(
      ...puestas.map((texto, i) =>
        h("button", { type: "button", class: "ficha", "aria-label": `Quitar «${texto}»`, onclick: () => { puestas.splice(i, 1); pintar(); entrada.focus(); } }, texto, icono("cerrar")),
      ),
    );
  };
  entrada.addEventListener("keydown", (evento) => {
    if (evento.key !== "Enter" || !entrada.value.trim()) return;
    evento.preventDefault(); // Añade la etiqueta en vez de enviar el formulario.
    anadir();
  });
  const fila = h("div", { class: "con-anadir" });
  entrada.replaceWith(fila);
  fila.append(entrada, boton("Añadir", { onclick: () => { anadir(); entrada.focus(); } }));
  nodo.append(propuestas, fichas);
  pintar();
  nodo.etiquetas = () => {
    anadir(); // Lo que esté escrito sin añadir también cuenta.
    return puestas.map((texto) => ({ nombre: texto, tipo }));
  };
  return nodo;
}

/** Nombre, etiquetas y notas: lo que se escribe al grabar y se puede corregir después. */
export function camposDescriptivos(conocidas, sesion = { nombre: "", notas: "", etiquetas: [] }) {
  const de = (tipo) => sesion.etiquetas.filter((e) => e.tipo === tipo).map((e) => e.nombre);
  const nombre = campo("Nombre", h("input", { maxlength: 80, autocomplete: "off", value: sesion.nombre }));
  const situacion = editorDeEtiquetas("Situación", "situacion", conocidas, de("situacion"), "Al menos una. Por ejemplo: «una persona andando» o «nadie en la habitación».");
  const configuracion = editorDeEtiquetas("Configuración (opcional)", "configuracion", conocidas, de("configuracion"), "Por ejemplo: «antena externa» o «puerta cerrada».");
  const notas = campo("Notas (opcional)", h("textarea", { maxlength: 2000, value: sesion.notas ?? "" }));
  return {
    nodos: [nombre, situacion, configuracion, notas],
    /** Los datos escritos, o null si falta algo, que queda señalado. */
    leer() {
      const datos = { nombre: nombre.entrada.value.trim(), notas: notas.entrada.value.trim() || null, etiquetas: [...situacion.etiquetas(), ...configuracion.etiquetas()] };
      if (!datos.nombre) return nombre.senalar("Escribe un nombre"), null;
      if (!datos.etiquetas.some((e) => e.tipo === "situacion")) return situacion.senalar("Añade al menos una etiqueta de situación"), null;
      return datos;
    },
  };
}
