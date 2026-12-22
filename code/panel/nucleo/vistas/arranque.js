// Lo común a todas las páginas, y la carga del código de la sección.

import { pedir } from "../comun/api.js";
import { avisar, cargando, noDisponible, vacio } from "../comun/avisos.js";
import { h, icono } from "../comun/dom.js";

const contenido = document.getElementById("contenido");
const { seccion, fallo, papel } = contenido.dataset;
const alInicio = () => h("a", { class: "boton", href: "/" }, "Ir al inicio");

// --- Tema ---
const tema = document.getElementById("tema");
const pintarTema = () => {
  const oscuro = document.documentElement.dataset.tema === "oscuro";
  tema.replaceChildren(icono(oscuro ? "tema_claro" : "tema_oscuro"));
  tema.setAttribute("aria-label", oscuro ? "Cambiar al tema claro" : "Cambiar al tema oscuro");
};
tema.addEventListener("click", () => window.cambiarTema());
addEventListener("tema", pintarTema);
pintarTema();

// --- Menús ---
const menus = [...document.querySelectorAll(".cabecera details, .barra details")];
document.addEventListener("click", (evento) => {
  for (const menu of menus) if (!menu.contains(evento.target)) menu.open = false;
});
document.addEventListener("keydown", (evento) => {
  if (evento.key !== "Escape") return;
  for (const menu of menus.filter((m) => m.open)) {
    menu.open = false;
    menu.querySelector("summary").focus();
  }
});
document.getElementById("salir").addEventListener("click", async (evento) => {
  evento.currentTarget.disabled = true;
  try {
    await pedir("/api/acceso/salir", { metodo: "POST" });
    location.replace("/entrar");
  } catch (error) {
    document.getElementById("salir").disabled = false;
    avisar(error.message);
  }
});

// --- Contenido ---
async function montar() {
  contenido.replaceChildren(cargando());
  try {
    const { montar: poner } = await import(`../${seccion}/pagina.js`);
    contenido.replaceChildren();
    await poner(contenido, { administrador: papel === "administrador" });
  } catch (error) {
    // El fallo de una sección se queda en su contenido (RNF-04).
    console.error(error);
    contenido.replaceChildren(noDisponible(() => location.reload()));
  }
}

const FALLOS = {
  "sin-permiso": () => vacio("No tienes permiso para ver esta página.", alInicio()),
  "no-existe": () => vacio("Esta página no existe.", alInicio()),
  "no-disponible": () => noDisponible(() => location.reload()),
};
if (fallo) contenido.replaceChildren(FALLOS[fallo]());
else montar();
