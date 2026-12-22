import { pedir } from "../comun/api.js";
import { cargando, etiqueta, noDisponible, nota, titulo, vacio } from "../comun/avisos.js";
import { direccion, h, icono } from "../comun/dom.js";
import { avisoDeGrabacion } from "../comun/grabacion.js";
import { fechaHora } from "../comun/tiempo.js";
import { cuantoDuro, estadoSesion, RAIZ } from "./comun.js";

export async function mostrar(contenido, url) {
  const filtro = new Set(url.getAll("etiqueta").map(Number));
  const elegidas = new Set();
  const filtros = h("div", { class: "filtro", role: "group", "aria-label": "Filtrar por etiquetas" });
  const cuerpo = h("div", {}, cargando());
  const nueva = h("a", { class: "boton principal", href: "/sesiones?nueva=1" }, icono("grabar"), "Nueva sesión");
  const motivo = nota("El módulo de grabación no funciona: se puede consultar lo grabado, pero no grabar, corregir ni eliminar.", { dibujo: "desconocido", hidden: true });
  const comparar = h("a", { class: "boton" }, icono("comparar"), "Comparar");
  const cuantas = h("span", { role: "status" });
  const barra = h("div", { class: "fila entre comparar", hidden: true }, cuantas, comparar);
  let grabando = null;

  contenido.append(
    titulo("Sesiones", "Periodos grabados con una etiqueta, para revisarlos y compararlos.", nueva),
    avisoDeGrabacion((grabacion) => {
      const puede = Boolean(grabacion?.disponible);
      motivo.hidden = puede;
      // Un enlace no se puede desactivar: sin destino, deja de serlo.
      if (puede) nueva.href = "/sesiones?nueva=1";
      else nueva.removeAttribute("href");
      nueva.setAttribute("aria-disabled", String(!puede));
      nueva.classList.toggle("atenuado", !puede);
      const ahora = grabacion?.estado?.sesion_id ?? null;
      if (grabando !== null && ahora !== grabando) cargar(); // Ha terminado una: ya tiene duración.
      grabando = ahora;
    }),
    h("div", { class: "pila" }, motivo, filtros, cuerpo, barra),
  );

  const pintarBarra = () => {
    barra.hidden = !elegidas.size;
    cuantas.textContent = elegidas.size === 1 ? "Elige otra para compararlas" : "2 elegidas";
    comparar.hidden = elegidas.size < 2;
    const [a, b] = elegidas;
    if (b) comparar.href = `/sesiones?a=${a}&b=${b}`;
    for (const casilla of cuerpo.querySelectorAll("input")) casilla.disabled = elegidas.size === 2 && !casilla.checked;
  };

  async function cargar() {
    try {
      const [{ sesiones }, etiquetas] = await Promise.all([
        pedir(RAIZ, { consulta: { etiqueta: [...filtro] } }),
        pedir(`${RAIZ}/etiquetas`),
      ]);
      filtros.replaceChildren(
        ...etiquetas.filter((e) => e.sesiones || filtro.has(e.id)).map((e) =>
          h("button", {
            type: "button", class: "ficha", "aria-pressed": String(filtro.has(e.id)),
            onclick: async () => {
              if (!filtro.delete(e.id)) filtro.add(e.id);
              direccion({ etiqueta: [...filtro] });
              await cargar();
              filtros.querySelector(`[data-id="${e.id}"]`)?.focus();
            },
            "data-id": e.id,
          }, e.nombre)),
      );
      elegidas.clear();
      if (!sesiones.length) {
        cuerpo.replaceChildren(vacio(filtro.size ? "Ninguna sesión tiene todas esas etiquetas." : "Todavía no hay sesiones grabadas.", null, "sesiones"));
      } else cuerpo.replaceChildren(h("ul", { class: "lista" }, sesiones.map(ficha)));
      pintarBarra();
    } catch (error) {
      cuerpo.replaceChildren(noDisponible(cargar, error.codigo === 503 ? "No disponible" : error.message));
    }
  }

  const ficha = (sesion) =>
    h("li", { class: "tarjeta" },
      h("label", { class: "elegir" },
        h("span", { class: "oculto" }, `Elegir «${sesion.nombre}» para comparar`),
        h("input", { type: "checkbox", onchange: (e) => { e.target.checked ? elegidas.add(sesion.id) : elegidas.delete(sesion.id); pintarBarra(); } })),
      h("div", { class: "fila entre" }, h("a", { href: `/sesiones?sesion=${sesion.id}` }, sesion.nombre), estadoSesion(sesion.estado)),
      h("div", { class: "fila entre" },
        h("p", { class: "datos tenue" }, `${fechaHora(sesion.inicio)} · `, h("span", { class: "numero" }, cuantoDuro(sesion))),
        h("div", { class: "fila" }, sesion.etiquetas.map((e) => etiqueta(e.nombre)))));

  await cargar();
}
