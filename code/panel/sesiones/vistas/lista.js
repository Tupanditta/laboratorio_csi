import { pedir } from "../comun/api.js";
import { avisar, cargando, etiqueta, noDisponible, nota, titulo, vacio } from "../comun/avisos.js";
import { boton, direccion, h, icono } from "../comun/dom.js";
import { avisoDeGrabacion } from "../comun/grabacion.js";
import { fechaHora } from "../comun/tiempo.js";
import { editarCarpeta, eliminarCarpeta, enlaces, leerCarpetas, organizar } from "./carpetas.js";
import { cuantoDuro, estadoSesion, RAIZ } from "./comun.js";

const SIN_CARPETA = "ninguna";

export async function mostrar(contenido, url) {
  const filtro = new Set(url.getAll("etiqueta").map(Number));
  let carpeta = url.get("carpeta"); // null: todas
  let puede = false;
  let visibles = [];
  const elegidas = new Set();
  const lateral = h("nav", { class: "carpetas", "aria-label": "Carpetas" });
  const deCarpeta = h("div");
  const filtros = h("div", { class: "filtro", role: "group", "aria-label": "Filtrar por etiquetas" });
  const cuerpo = h("div", {}, cargando());
  const nueva = h("a", { class: "boton principal", href: "/sesiones?nueva=1" }, icono("grabar"), "Nueva sesión");
  const motivo = nota("El módulo de grabación no funciona: se puede consultar lo grabado, pero no grabar, corregir, eliminar ni organizar en carpetas.", { dibujo: "desconocido", hidden: true });
  const comparar = h("a", { class: "boton" }, icono("comparar"), "Comparar");
  const enCarpetas = boton("Carpetas", { icono: "carpeta", onclick: async () => {
    if (await organizar(visibles.filter((s) => elegidas.has(s.id)))) await cargar();
  } });
  const cuantas = h("span", { role: "status" });
  const barra = h("div", { class: "fila entre comparar", hidden: true }, cuantas, h("div", { class: "fila" }, enCarpetas, comparar));
  let grabando = null;

  contenido.append(
    titulo("Sesiones", "Periodos grabados con una etiqueta, para revisarlos y compararlos.", nueva),
    avisoDeGrabacion((grabacion) => {
      puede = Boolean(grabacion?.disponible);
      motivo.hidden = puede;
      // Un enlace no se puede desactivar: sin destino, deja de serlo.
      ponerEnlace();
      nueva.setAttribute("aria-disabled", String(!puede));
      nueva.classList.toggle("atenuado", !puede);
      for (const b of [enCarpetas, ...lateral.querySelectorAll(".crear"), ...deCarpeta.querySelectorAll("button")]) b.disabled = !puede;
      const ahora = grabacion?.estado?.sesion_id ?? null;
      if (grabando !== null && ahora !== grabando) cargar(); // Ha terminado una: ya tiene duración.
      grabando = ahora;
    }),
    h("div", { class: "pila" }, motivo, h("div", { class: "con-carpetas" }, lateral, h("div", { class: "pila" }, deCarpeta, filtros, cuerpo, barra))),
  );

  function ponerEnlace() {
    // Lo que se grabe desde una carpeta se guarda, de entrada, en ella.
    const dentro = carpeta && carpeta !== SIN_CARPETA ? `&carpeta=${carpeta}` : "";
    if (puede) nueva.href = `/sesiones?nueva=1${dentro}`;
    else nueva.removeAttribute("href");
  }

  function pintarCarpetas({ carpetas, total, sin_carpeta: sueltas }) {
    const actual = carpetas.find((c) => String(c.id) === carpeta);
    if (carpeta !== SIN_CARPETA && !actual) carpeta = null; // La han eliminado en otra ventana.
    const opcion = (valor, nombre, cuantas) =>
      h("button", {
        type: "button", class: "carpeta", "aria-current": valor === carpeta && "true", "data-carpeta": valor ?? "",
        onclick: async () => {
          carpeta = valor;
          await cargar();
          lateral.querySelector("[aria-current]")?.focus();
        },
      }, icono(valor === null ? "sesiones" : "carpeta"), h("span", {}, nombre), h("span", { class: "tenue numero" }, String(cuantas)));
    const crear = boton("Nueva carpeta", {
      icono: "carpeta_nueva", clase: "sencillo crear", disabled: !puede,
      onclick: async () => {
        const id = await editarCarpeta();
        if (!id) return;
        carpeta = String(id);
        await cargar();
      },
    });
    lateral.replaceChildren(
      opcion(null, "Todas", total),
      ...carpetas.map((c) => opcion(String(c.id), c.nombre, c.sesiones)),
      ...(carpetas.length ? [opcion(SIN_CARPETA, "Sin carpeta", sueltas)] : []),
      crear,
    );
    deCarpeta.hidden = !actual;
    deCarpeta.replaceChildren(...(actual ? [h("div", { class: "fila entre" },
      h("h2", {}, actual.nombre),
      h("div", { class: "fila" },
        boton("Cambiar el nombre", { clase: "sencillo", disabled: !puede, onclick: async () => (await editarCarpeta(actual)) && cargar() }),
        boton("Eliminar carpeta", { clase: "sencillo", disabled: !puede, onclick: async () => {
          if (!(await eliminarCarpeta(actual))) return;
          avisar(`Carpeta «${actual.nombre}» eliminada`);
          carpeta = null;
          await cargar();
        } })))] : []));
    direccion({ carpeta });
    ponerEnlace();
  }

  const pintarBarra = () => {
    barra.hidden = !elegidas.size;
    cuantas.textContent = elegidas.size === 1 ? "1 elegida" : `${elegidas.size} elegidas`;
    comparar.hidden = elegidas.size !== 2; // Solo se comparan de dos en dos.
    const [a, b] = elegidas;
    if (b) comparar.href = `/sesiones?a=${a}&b=${b}`;
  };

  let vez = 0;
  async function cargar() {
    try {
      const esta = ++vez;
      const carpetas = await leerCarpetas();
      if (esta !== vez) return; // Se ha elegido otra carpeta mientras tanto.
      pintarCarpetas(carpetas);
      const donde = carpeta === SIN_CARPETA ? { sin_carpeta: true } : { carpeta };
      const [{ sesiones }, etiquetas] = await Promise.all([
        pedir(RAIZ, { consulta: { etiqueta: [...filtro], ...donde } }),
        pedir(`${RAIZ}/etiquetas`),
      ]);
      if (esta !== vez) return;
      visibles = sesiones;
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
        cuerpo.replaceChildren(vacio(filtro.size ? "Aquí no hay ninguna sesión con todas esas etiquetas." : carpeta === SIN_CARPETA ? "Todas las sesiones están en alguna carpeta." : carpeta ? "Esta carpeta está vacía. Elige sesiones en «Todas» y pulsa «Carpetas» para guardarlas aquí." : "Todavía no hay sesiones grabadas.", null, "sesiones"));
      } else cuerpo.replaceChildren(h("ul", { class: "lista" }, sesiones.map(ficha)));
      pintarBarra();
    } catch (error) {
      cuerpo.replaceChildren(noDisponible(cargar, error.codigo === 503 ? "No disponible" : error.message));
    }
  }

  const ficha = (sesion) =>
    h("li", { class: "tarjeta" },
      h("label", { class: "elegir" },
        h("span", { class: "oculto" }, `Elegir «${sesion.nombre}»`),
        h("input", { type: "checkbox", onchange: (e) => { e.target.checked ? elegidas.add(sesion.id) : elegidas.delete(sesion.id); pintarBarra(); } })),
      h("div", { class: "fila entre" }, h("a", { href: `/sesiones?sesion=${sesion.id}` }, sesion.nombre), estadoSesion(sesion.estado)),
      h("div", { class: "fila entre" },
        h("p", { class: "datos tenue" }, `${fechaHora(sesion.inicio)} · `, h("span", { class: "numero" }, cuantoDuro(sesion))),
        h("div", { class: "fila" }, enlaces(sesion.carpetas.filter((c) => String(c.id) !== carpeta)), sesion.etiquetas.map((e) => etiqueta(e.nombre)))));

  await cargar();
}
