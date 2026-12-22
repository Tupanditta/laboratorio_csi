// Grabar, revisar y comparar sesiones (CU-08 y CU-09). La dirección dice qué pantalla se ve.

import { cargarEstilosDeGraficas } from "../comun/etapas.js";
import { estilos } from "../comun/estilos.js";

export async function montar(contenido) {
  await Promise.all([estilos("sesiones/sesiones.css"), cargarEstilosDeGraficas()]);
  const url = new URLSearchParams(location.search);
  const cual = url.has("nueva") ? "nueva" : url.has("sesion") ? "detalle" : url.has("a") && url.has("b") ? "comparar" : "lista";
  const pantalla = await import(`./${cual}.js`);
  await pantalla.mostrar(contenido, url);
}
