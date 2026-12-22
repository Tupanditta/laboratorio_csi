// Estado actual de cada habitación, en directo (CU-03).

import { seguir } from "../comun/api.js";
import { avisoDeCorte, cargando, insignia, noDisponible, textoEstado, titulo, vacio } from "../comun/avisos.js";
import { escribir, h } from "../comun/dom.js";
import { estilos } from "../comun/estilos.js";
import { duracion, Reloj } from "../comun/tiempo.js";

const porNombre = new Intl.Collator("es", { numeric: true, sensitivity: "base" });

export async function montar(contenido, { administrador }) {
  await estilos("estado/estado.css");
  const reloj = new Reloj();
  const tarjetas = new Map(); // Las mismas mientras exista la habitación, para que nada se mueva.
  const lista = h("ul", { class: "habitaciones" });
  const cuerpo = h("div", {}, cargando());
  const anuncio = h("p", { class: "oculto", role: "status" });
  const [corte, alCambiarConexion] = avisoDeCorte(cuerpo);
  contenido.append(titulo("Estado actual", "Lectura wifi por habitación, sin cámaras."), corte, cuerpo, anuncio);

  const poner = (nodo) => {
    if (cuerpo.firstChild !== nodo) cuerpo.replaceChildren(nodo);
  };
  const crear = () => {
    const nombre = h("h2");
    const estado = h("div");
    const tiempo = h("p", { class: "tiempo tenue" });
    return { nodo: h("li", { class: "tarjeta" }, nombre, estado, tiempo), nombre, estado, tiempo, datos: null };
  };
  const pintarTiempo = ({ tiempo, datos: { desde, estimado } }) => {
    const texto = desde === null ? "" : `desde hace ${estimado ? "al menos " : ""}${duracion(reloj.ahora - desde)}`;
    escribir(tiempo, texto);
  };

  const pintar = ({ hora, habitaciones }) => {
    reloj.poner(hora);
    if (!habitaciones.length) {
      tarjetas.clear();
      const ir = administrador && h("a", { class: "boton", href: "/configuracion" }, "Ir a Configuración");
      return poner(vacio("Todavía no hay habitaciones con sensor.", ir, "habitacion"));
    }
    habitaciones.sort((a, b) => porNombre.compare(a.nombre, b.nombre) || a.id - b.id);
    const cambios = [];
    const presentes = new Set(habitaciones.map((h) => h.id));
    for (const id of tarjetas.keys()) if (!presentes.has(id)) tarjetas.delete(id);
    for (const datos of habitaciones) {
      const nueva = !tarjetas.has(datos.id);
      if (nueva) tarjetas.set(datos.id, crear());
      const tarjeta = tarjetas.get(datos.id);
      escribir(tarjeta.nombre, datos.nombre);
      if (tarjeta.datos?.estado !== datos.estado) {
        tarjeta.estado.replaceChildren(insignia(datos.estado));
        if (!nueva) cambios.push(`${datos.nombre}: ${textoEstado(datos.estado)}`);
      }
      tarjeta.datos = datos;
      pintarTiempo(tarjeta);
    }
    const nodos = habitaciones.map((h) => tarjetas.get(h.id).nodo);
    if (nodos.length !== lista.children.length || nodos.some((n, i) => n !== lista.children[i])) {
      lista.replaceChildren(...nodos);
    }
    poner(lista);
    if (cambios.length) anuncio.textContent = cambios.join(". ");
  };

  let parar = null;
  const empezar = () => {
    parar?.();
    parar = seguir("/api/estado/vivo", { estado: pintar, no_disponible: () => poner(noDisponible(empezar)) }, alCambiarConexion);
  };
  empezar();
  setInterval(() => tarjetas.forEach(pintarTiempo), 1000);
}
