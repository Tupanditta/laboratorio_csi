// El aviso de que se está grabando, para el laboratorio y las sesiones (interfaz.md, 2.2).

import { pedir, repetir } from "./api.js";
import { ocupado } from "./avisos.js";
import { boton, escribir, h, icono } from "./dom.js";
import { cronometro, Reloj } from "./tiempo.js";

const CADA_MS = 3000;

/** `alCambiar(grabacion)` recibe cada respuesta: si se puede grabar y qué se está grabando. */
export function avisoDeGrabacion(alCambiar = () => {}) {
  const reloj = new Reloj();
  let actual = null;
  const nombre = h("strong");
  const tiempo = h("span", { class: "numero" });
  const recuento = h("span", { class: "tiempo" });
  const mal = h("p", { class: "mal", role: "alert" });
  const detener = boton("Detener", {
    icono: "parar", clase: "empuja",
    onclick: async () => {
      const { sesion_id: id } = actual.estado;
      mal.textContent = "";
      try {
        await ocupado(detener, "Deteniendo…", () => pedir(`/api/sesiones/${id}/detener`, { metodo: "POST" }));
        location.assign(`/sesiones?sesion=${id}`);
      } catch (error) {
        mal.textContent = error.message;
      }
    },
  });
  const nodo = h("section", { class: "grabacion", "aria-label": "Grabación en curso", hidden: true },
    h("div", { class: "fila" }, icono("grabar"), h("span", {}, "Grabando ", nombre), tiempo, recuento, detener), mal);
  const pintarTiempo = () => {
    if (!nodo.hidden) escribir(tiempo, cronometro(reloj.ahora - actual.estado.inicio));
  };
  repetir(async () => {
    try {
      actual = await pedir("/api/sesiones/grabacion");
    } catch {
      actual = null; // Sin la sección de sesiones no se sabe, y el resto de la página sigue.
    }
    if (actual) reloj.poner(actual.hora);
    nodo.hidden = !actual?.estado?.sesion_id;
    if (!nodo.hidden) {
      const { lecturas, csi } = actual.estado;
      escribir(nombre, actual.nombre ? `«${actual.nombre}»` : "una sesión");
      const perdidos = lecturas.perdidos + csi.perdidos;
      escribir(recuento, `${lecturas.recibidos + csi.recibidos} datos${perdidos ? `, ${perdidos} perdidos` : ""}`);
      pintarTiempo();
    }
    alCambiar(actual);
  }, CADA_MS);
  setInterval(pintarTiempo, 1000);
  return nodo;
}
