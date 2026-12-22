// Situaciones comunes a todas las páginas (interfaz.md, sección 2.5).

import { boton, h, icono, nuevoId } from "./dom.js";

const ESTADOS = {
  movimiento: "Movimiento",
  sin_movimiento: "Sin movimiento",
  calibrando: "Calibrando",
  sin_datos: "Sin datos",
  funciona: "Funciona",
  caido: "Caído",
  desconocido: "Desconocido",
};
const ICONO = { caido: "fallo" };
export const textoEstado = (estado) => ESTADOS[estado] ?? estado;

export function insignia(estado, clase = "") {
  const dibujo = estado in ESTADOS ? (ICONO[estado] ?? estado) : "desconocido";
  return h("span", { class: `insignia ${estado in ESTADOS ? estado : ""} ${clase}` }, icono(dibujo), textoEstado(estado));
}

export const etiqueta = (texto, clase = "") => h("span", { class: `insignia sola ${clase}` }, texto);

export function titulo(texto, explicacion, ...acciones) {
  return h(
    "div",
    { class: "titulo" },
    h("div", {}, h("h1", {}, texto), explicacion && h("p", { class: "tenue" }, explicacion)),
    ...acciones,
  );
}

export const cargando = () =>
  h("div", { class: "hueco-carga", role: "status" }, h("span", { class: "oculto" }, "Cargando"));

export const vacio = (texto, accion, dibujo = "aviso") =>
  h("div", { class: "situacion" }, icono(dibujo), h("p", {}, texto), accion);

export function noDisponible(reintentar, texto = "No disponible") {
  return h(
    "div",
    { class: "situacion", role: "alert" },
    icono("sin_datos"),
    h("p", {}, texto),
    reintentar && boton("Reintentar", { onclick: reintentar }),
  );
}

export function nota(texto, { clase = "", dibujo = "aviso", ...atributos } = {}) {
  return h("div", { class: `nota ${clase}`, ...atributos }, icono(dibujo), h("div", {}, texto));
}

/** «Sin conexión con el panel», con lo último recibido atenuado. */
export function avisoDeCorte(contenido) {
  const aviso = nota("Sin conexión con el panel. Se muestra lo último que se recibió.", {
    clase: "corte", dibujo: "sin_datos", role: "status", hidden: true,
  });
  return [
    aviso,
    (conectado) => {
      aviso.hidden = conectado;
      contenido.classList.toggle("atenuado", !conectado);
    },
  ];
}

/** Un mensaje breve de que algo ha salido bien. */
let borrar = null;
export function avisar(texto) {
  let sitio = document.querySelector(".mensaje");
  if (!sitio) document.body.append((sitio = h("div", { class: "mensaje", role: "status" })));
  clearTimeout(borrar);
  sitio.textContent = texto;
  borrar = setTimeout(() => (sitio.textContent = ""), 5000);
}

/** Desactiva el botón y dice qué se está haciendo hasta que termine. */
export async function ocupado(nodo, texto, accion) {
  const antes = [...nodo.childNodes];
  nodo.disabled = true;
  nodo.replaceChildren(texto);
  try {
    return await accion();
  } finally {
    nodo.disabled = false;
    nodo.replaceChildren(...antes);
  }
}

/** Abre una ventana con ese contenido. `cerrar(valor)` la cierra y resuelve la promesa. */
export function ventana(texto, crear) {
  return new Promise((resolver) => {
    const id = nuevoId();
    const nodo = h("dialog", { "aria-labelledby": id });
    let valor;
    const cerrar = (resultado) => {
      valor = resultado;
      nodo.close();
    };
    nodo.append(h("div", { class: "formulario" }, h("h2", { id }, texto), crear(cerrar)));
    nodo.addEventListener("close", () => {
      nodo.remove();
      resolver(valor);
    });
    document.body.append(nodo);
    nodo.showModal();
  });
}

/** Pide confirmación. Si `accion` falla, el motivo se ve en la misma ventana. */
export function confirmar(texto, explicacion, aceptar, haciendo, accion) {
  return ventana(texto, (cerrar) => {
    const mal = h("p", { class: "mal", role: "alert" });
    const si = boton(aceptar, {
      clase: "principal",
      onclick: async () => {
        mal.textContent = "";
        try {
          await ocupado(si, haciendo, accion);
          cerrar(true);
        } catch (error) {
          mal.textContent = error.message;
        }
      },
    });
    return h(
      "div",
      { class: "formulario" },
      h("p", {}, explicacion),
      mal,
      h("div", { class: "acciones" }, boton("Cancelar", { onclick: () => cerrar(false) }), si),
    );
  });
}

/**
 * Un formulario en una ventana. `guardar` recibe los datos y puede fallar:
 * el motivo se ve sin borrar lo escrito.
 */
export function formulario(texto, cuerpo, aceptar, haciendo, guardar) {
  return ventana(texto, (cerrar) => {
    const mal = h("p", { class: "mal", role: "alert" });
    const enviar = h("button", { class: "boton principal" }, aceptar);
    return h(
      "form",
      {
        novalidate: true,
        onsubmit: async (evento) => {
          evento.preventDefault();
          if (enviar.disabled) return;
          mal.textContent = "";
          try {
            const resultado = await ocupado(enviar, haciendo, guardar);
            if (resultado !== false) cerrar(resultado ?? true);
          } catch (error) {
            mal.textContent = error.message;
          }
        },
      },
      ...[cuerpo].flat(),
      mal,
      h("div", { class: "acciones" }, boton("Cancelar", { onclick: () => cerrar(false) }), enviar),
    );
  });
}
