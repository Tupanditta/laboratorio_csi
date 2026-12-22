// Si funciona cada parte del sistema (CU-07).

import { pedir, repetir } from "../comun/api.js";
import { avisoDeCorte, cargando, insignia, noDisponible, nota, titulo, vacio } from "../comun/avisos.js";
import { h } from "../comun/dom.js";
import { estilos } from "../comun/estilos.js";
import { duracion } from "../comun/tiempo.js";

const CADA_MS = 5000;
const MODULOS = { ingesta: "Ingesta", captura: "Captura", analisis: "Análisis", panel: "Panel", simulador: "Simulador" };
const QUE_HACE = {
  ingesta: "Registra los movimientos",
  captura: "Recibe la señal en bruto y graba las sesiones",
  analisis: "Ejecuta los algoritmos propios",
  panel: "Muestra esta página",
  simulador: "Imita sensores para hacer pruebas",
};
const nombreDe = (modulo) => MODULOS[modulo] ?? modulo;

export async function montar(contenido) {
  await estilos("salud/salud.css");
  const cuerpo = h("div", { class: "pila dos" }, cargando());
  const [corte, alCambiar] = avisoDeCorte(cuerpo);
  const anuncio = h("p", { class: "oculto", role: "status" });
  contenido.append(titulo("Salud del sistema", "Si funciona cada parte y cuándo dio señal por última vez."), corte, cuerpo, anuncio);
  let hay = false;
  const consultar = async () => {
    try {
      const informe = await pedir("/api/salud");
      const { texto, nodos } = pintar(informe);
      cuerpo.replaceChildren(...nodos);
      if (anuncio.textContent !== texto) anuncio.textContent = texto;
      hay = true;
      alCambiar(true);
    } catch (error) {
      if (error.codigo === 0 && hay) return alCambiar(false);
      hay = false;
      alCambiar(true);
      cuerpo.replaceChildren(noDisponible(consultar, error.codigo === 503 ? "No disponible" : error.message));
    }
  };
  repetir(consultar, CADA_MS);
}

function resumir({ broker, modulos, sensores }) {
  const caidos = [
    broker.estado === "caido" && "el broker",
    ...modulos.filter((m) => m.estado === "caido").map((m) => nombreDe(m.nombre)),
    ...(sensores ?? []).filter((s) => s.estado === "caido").map((s) => `el sensor «${s.nombre}»`),
  ].filter(Boolean);
  if (caidos.length) {
    const lista = new Intl.ListFormat("es", { type: "conjunction" }).format(caidos);
    return ["fallo", `${caidos.length > 1 ? "No funcionan" : "No funciona"} ${lista}`];
  }
  const dudas = [broker, ...modulos, ...(sensores ?? [])].some((x) => x.estado === "desconocido") || sensores === null;
  return dudas ? ["", "Hay partes de las que no se sabe si funcionan"] : ["bien", "Todo funciona"];
}

function pintar(informe) {
  const { hora, broker, modulos, sensores } = informe;
  const senal = ({ estado, ultima_senal }) =>
    ultima_senal === null ? "Sin señal todavía" : estado === "funciona" && hora - ultima_senal < 15_000 ? "Da señal ahora" : `Última señal hace ${duracion(hora - ultima_senal)}`;
  const fila = (nombre, parte, detalles, afecta) =>
    h("li", {},
      h("div", {}, h("h3", {}, nombre), detalles.filter(Boolean).map((d) => h("p", { class: "tenue" }, d))),
      insignia(parte.estado),
      afecta && h("p", { class: "afecta" }, `${afecta}.`));
  const grupo = (nombre, filas) => h("section", {}, h("h2", { class: "partes-titulo" }, nombre), h("ul", { class: "partes" }, filas));

  const [clase, texto] = resumir(informe);
  const resumen = nota(texto, { clase: `resumen ${clase}`, dibujo: { bien: "funciona", fallo: "fallo", "": "desconocido" }[clase] });
  const servidor = grupo("Servidor", [
    fila("Broker", broker, ["Reparte los mensajes entre sensores y módulos", senal(broker)],
      broker.estado === "caido" && "No llega nada de los sensores ni de los demás módulos"),
    ...modulos.map((m) =>
      fila(nombreDe(m.nombre), m, [QUE_HACE[m.nombre], m.version ? `Versión ${m.version} · ${senal(m)}` : senal(m)], m.afecta)),
  ]);
  const deSensores = sensores === null
    ? h("section", {}, h("h2", { class: "partes-titulo" }, "Sensores"), nota("No se pueden leer los datos de los sensores.", { dibujo: "desconocido" }))
    : sensores.length
      ? grupo("Sensores", sensores.map((s) => fila(s.nombre, s, [`${s.habitacion ?? "Sin habitación"} · ${s.id}`, s.detalle, s.ultima_senal !== null && senal(s)])))
      : h("section", {}, h("h2", { class: "partes-titulo" }, "Sensores"), h("div", { class: "tarjeta" }, vacio("Todavía no hay sensores registrados.", h("a", { class: "boton", href: "/configuracion" }, "Ir a Configuración"), "sensor")));
  return { texto, nodos: [resumen, servidor, deSensores] };
}
