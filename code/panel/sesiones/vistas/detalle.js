import { pedir, repetir } from "../comun/api.js";
import { avisar, cargando, confirmar, etiqueta, formulario, noDisponible, nota, titulo, vacio } from "../comun/avisos.js";
import { boton, campo, direccion, escribir, h, selector } from "../comun/dom.js";
import { crearEtapas, ESPECTRE, nombreAlgoritmo } from "../comun/etapas.js";
import { avisoDeGrabacion } from "../comun/grabacion.js";
import { cronometro, fechaHora, horaExacta } from "../comun/tiempo.js";
import { enlaces, organizar } from "./carpetas.js";
import { camposDescriptivos, cuantoDuro, estadoSesion, MODOS, RAIZ, RECUERDA, volver } from "./comun.js";
import { analisisDe, cargarLinea, preparar } from "./linea.js";

const PASO_MS = 250; // Lo que avanza el cursor con cada pulsación de una flecha.

export async function mostrar(contenido, url) {
  const id = Number(url.get("sesion"));
  const cabecera = h("div");
  const cuerpo = h("div", { class: "pila" }, cargando());
  const editar = boton("Corregir", { icono: "editar", onclick: () => corregir() });
  const carpetas = boton("Carpetas", { icono: "carpeta", onclick: async () => {
    if (!(await organizar([sesion]))) return;
    // Solo cambian las carpetas: lo que se estaba viendo se queda como está.
    ({ carpetas: sesion.carpetas } = await pedir(`${RAIZ}/${id}`).catch(() => sesion));
    pintarCarpetas();
  } });
  const suyas = h("div", { class: "fila" });
  const pintarCarpetas = () => {
    suyas.hidden = !sesion.carpetas.length;
    suyas.replaceChildren(...enlaces(sesion.carpetas));
  };
  const quitar = boton("Eliminar", { icono: "borrar", onclick: () => eliminar() });
  const motivo = nota("El módulo de grabación no funciona: se puede consultar la sesión, pero no corregirla, eliminarla ni cambiarla de carpeta.", { dibujo: "desconocido", hidden: true });
  let sesion = null;
  let disponible = false;
  let terminar = null;
  contenido.append(volver(), cabecera, avisoDeGrabacion((grabacion) => {
    disponible = Boolean(grabacion?.disponible);
    motivo.hidden = disponible;
    permitir();
    if (sesion?.estado === "en_curso" && grabacion?.disponible && grabacion.estado?.sesion_id !== id) cargar();
  }), h("div", { class: "pila" }, motivo, suyas, cuerpo));

  const permitir = () => {
    editar.disabled = carpetas.disabled = !disponible;
    quitar.disabled = !disponible || sesion?.estado === "en_curso";
    quitar.title = sesion?.estado === "en_curso" ? "Antes hay que detenerla" : "";
  };

  async function cargar() {
    try {
      sesion = await pedir(`${RAIZ}/${id}`);
    } catch (error) {
      cuerpo.replaceChildren(
        error.codigo === 404 || error.codigo === 422 ? vacio("Esa sesión no existe. Puede que se haya eliminado.", null, "sesiones") : noDisponible(cargar, error.codigo === 503 ? "No disponible" : error.message));
      return;
    }
    document.title = `${sesion.nombre} — Ondas`;
    pintarCabecera();
    terminar?.();
    terminar = null;
    if (sesion.estado === "en_curso") {
      const datos = h("div", {}, configuracion());
      cuerpo.replaceChildren(nota("Se está grabando. Cuando la detengas podrás recorrerla aquí."), datos);
      terminar = repetir(async () => {
        const nueva = await pedir(`${RAIZ}/${id}`).catch(() => null);
        if (nueva?.estado === "en_curso") {
          sesion = nueva;
          datos.replaceChildren(configuracion());
        } else if (nueva) cargar();
      }, 5000);
      return;
    }
    const etapas = h("div", { class: "pila" }, cargando());
    cuerpo.replaceChildren(configuracion(), etapas);
    recorrer(etapas);
  }

  function pintarCabecera() {
    permitir();
    pintarCarpetas();
    cabecera.replaceChildren(titulo(sesion.nombre, `${fechaHora(sesion.inicio)} · ${cuantoDuro(sesion)}`, h("div", { class: "fila" }, estadoSesion(sesion.estado), carpetas, editar, quitar)));
  }

  function configuracion() {
    const recuento = (nombre, { recibidos, perdidos }) => (recibidos || perdidos ? `${nombre}: ${recibidos} recibidos, ${perdidos} perdidos` : null);
    const dato = (nombre, ...valor) => h("div", {}, h("dt", {}, nombre), h("dd", {}, ...valor));
    const sinResultados = sesion.sensores.some((s) => s.csi.recibidos) && !sesion.algoritmos.some((a) => a.resultados);
    return h("section", { class: "tarjeta formulario" },
      h("div", { class: "fila" }, sesion.etiquetas.map((e) => etiqueta(e.nombre))),
      h("dl", { class: "detalles" },
        sesion.sensores.map((s) =>
          dato(s.id, [
            `${s.habitacion ?? "Sin habitación"}, antena ${s.antena}`,
            `${MODOS.find(([m]) => m === s.modo)?.[1]}${s.distancia_m ? `, a ${s.distancia_m.toLocaleString("es-ES")} m` : ""}`,
            recuento("Lecturas", s.lecturas), recuento("Señal en bruto", s.csi),
          ].filter(Boolean).join("\n"))),
        sesion.algoritmos.map((a) => dato(nombreAlgoritmo(a.nombre), `Versión ${a.version}${a.resultados ? `\n${a.resultados} resultados` : ""}`)),
        sesion.notas && dato("Notas", sesion.notas)),
      sinResultados && nota("No hay resultados de los algoritmos propios: el módulo de análisis no funcionaba mientras se grababa.", { clase: "discreta" }));
  }

  // --- Corregir y eliminar ---
  async function corregir() {
    const conocidas = await pedir(`${RAIZ}/etiquetas`).catch(() => []);
    const campos = camposDescriptivos(conocidas, sesion);
    const hecho = await formulario("Corregir la sesión", [nota(RECUERDA), ...campos.nodos], "Guardar", "Guardando…", async () => {
      const datos = campos.leer();
      if (!datos) return false;
      await pedir(`${RAIZ}/${id}`, { metodo: "PUT", datos });
    });
    if (hecho) {
      avisar("Sesión corregida");
      await cargar();
    }
  }
  async function eliminar() {
    const hecho = await confirmar(`¿Eliminar «${sesion.nombre}»?`, "Se borrarán la sesión y todos sus datos grabados. No se puede deshacer.", "Eliminar", "Eliminando…", () => pedir(`${RAIZ}/${id}`, { metodo: "DELETE" }));
    if (hecho) location.replace("/sesiones");
  }

  // --- Recorrer lo grabado ---
  async function recorrer(sitio) {
    const conDatos = sesion.sensores.filter((s) => analisisDe(sesion, s).length);
    if (!conDatos.length) return sitio.replaceChildren(vacio("Esta sesión no tiene datos.", null, "sin_datos"));
    const total = Math.max(1, (sesion.fin ?? sesion.inicio) - sesion.inicio);
    const elegirSensor = selector(conDatos.map((s) => [s.id, s.habitacion ? `${s.habitacion} (${s.id})` : s.id]), url.get("sensor") ?? (conDatos.find((s) => s.csi.recibidos) ?? conDatos[0]).id);
    const elegirAnalisis = selector([], null);
    const cursor = h("input", { type: "range", min: 0, max: total, step: PASO_MS, "aria-label": "Instante de la sesión" });
    const momento = h("span", { class: "numero" });
    const linea = h("div", { class: "tarjeta linea" }, h("div", { class: "fila entre" }, h("strong", {}, "Instante"), momento), cursor);
    const mal = h("p", { class: "mal", role: "alert" });
    const enX = (x) => `a los ${cronometro(x * 1000)}`;
    const etapas = crearEtapas({ ejeX: (x) => cronometro(x * 1000), enX, alElegir: (x) => mover(x * 1000) });
    const zona = h("div", {}, cargando());
    let datos = null;
    let series = null;
    let instante = null;
    let peticion = null;
    let vez = 0;
    sitio.replaceChildren(h("div", { class: "elecciones" }, campo("Sensor", elegirSensor), campo("Algoritmo", elegirAnalisis)), linea, mal, zona);

    const pintar = () => {
      const algoritmo = elegirAnalisis.value;
      const x = Number(cursor.value) / 1000;
      const estado = { algoritmo, pasos: [], rango: [0, total / 1000], marca: x, bandas: series.bandas, lecturas: series.lecturas.datos, decision: series.decision.datos };
      if (algoritmo === ESPECTRE) {
        const lectura = instante?.lectura;
        estado.conclusion = lectura && lectura.movimiento !== null ? (lectura.movimiento ? "movimiento" : "sin_movimiento") : null;
        estado.desde = lectura ? desdeCuando(lectura) : null;
      } else {
        const resultado = instante?.resultados.find((r) => r.algoritmo === algoritmo);
        estado.csi = instante?.csi;
        estado.ilegible = instante?.csi_ilegible;
        estado.pasos = (resultado?.pasos ?? []).map((p) => ({ ...p, serie: series.pasos.get(p.nombre)?.datos }));
        estado.parametros = resultado?.parametros;
        estado.conclusion = resultado?.conclusion ?? null;
        estado.desde = resultado ? desdeCuando(resultado) : null;
      }
      if (zona.firstChild !== etapas.nodo) zona.replaceChildren(etapas.nodo);
      etapas.poner(estado);
    };
    /** Desde cuándo se mantenía ese resultado, según el tramo en el que cae. */
    const desdeCuando = ({ instante: suyo }) => {
      const x = (suyo - sesion.inicio) / 1000;
      const dentro = series.bandas.find(([a, b]) => x >= a && x < b) ?? series.bandas.find(([a, b]) => x === a && a === b);
      const antes = series.bandas.filter(([, b]) => b <= x).at(-1);
      const inicio = dentro ? dentro[0] : (antes?.[1] ?? null);
      return inicio === null ? "desde el inicio de la sesión" : `desde los ${cronometro(inicio * 1000)}`;
    };
    const pedirInstante = async () => {
      peticion?.abort();
      const esta = (peticion = new AbortController());
      try {
        const nuevo = await pedir(`${RAIZ}/${id}/instante`, { consulta: { sensor: elegirSensor.value, instante: sesion.inicio + Number(cursor.value) }, senal: esta.signal });
        if (esta !== peticion) return;
        instante = nuevo;
        mal.textContent = "";
        pintar();
      } catch (error) {
        if (error.name !== "AbortError") mal.textContent = `No se han podido leer los valores de este instante. ${error.message}`;
      }
    };
    const escribirMomento = () => {
      const ms = Number(cursor.value);
      escribir(momento, `${cronometro(ms)},${Math.floor((ms % 1000) / 100)} · ${horaExacta(sesion.inicio + ms)}`);
      cursor.setAttribute("aria-valuetext", cronometro(ms));
    };
    let espera = null;
    const mover = (ms) => {
      if (ms !== undefined) cursor.value = Math.min(total, Math.max(0, ms));
      escribirMomento();
      if (series) pintar();
      clearTimeout(espera);
      espera = setTimeout(() => {
        direccion({ instante: cursor.value });
        pedirInstante();
      }, 60);
    };
    cursor.addEventListener("input", () => mover());

    const elegirAlgoritmo = () => {
      direccion({ algoritmo: elegirAnalisis.value });
      series = preparar(sesion, datos, elegirAnalisis.value);
      pintar();
    };
    const elegir = async () => {
      const esta = ++vez;
      const sensor = conDatos.find((s) => s.id === elegirSensor.value);
      const opciones = analisisDe(sesion, sensor);
      elegirAnalisis.replaceChildren(...opciones.map(([v, t]) => h("option", { value: v }, t)));
      const pedido = url.get("algoritmo");
      elegirAnalisis.value = opciones.some(([v]) => v === pedido) ? pedido : opciones[0][0];
      direccion({ sensor: sensor.id });
      zona.replaceChildren(cargando());
      try {
        const nuevos = await cargarLinea(sesion, sensor.id);
        if (esta !== vez) return;
        [datos, instante] = [nuevos, null];
        series = preparar(sesion, datos, elegirAnalisis.value);
        await pedirInstante();
        if (esta === vez) elegirAlgoritmo();
      } catch (error) {
        if (esta === vez) zona.replaceChildren(noDisponible(elegir, error.message));
      }
    };
    elegirSensor.addEventListener("change", elegir);
    elegirAnalisis.addEventListener("change", elegirAlgoritmo);
    cursor.value = url.has("instante") ? url.get("instante") : Math.min(total / 2, total);
    escribirMomento();
    await elegir();
  }

  await cargar();
}
