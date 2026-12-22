// Movimientos pasados e intervalos sin datos (CU-04).

import { pedir } from "../comun/api.js";
import { cargando, etiqueta, noDisponible, nota, ocupado, textoEstado, titulo, vacio } from "../comun/avisos.js";
import { boton, campo, direccion, h, icono, selector } from "../comun/dom.js";
import { estilos } from "../comun/estilos.js";
import { dia, duracion, fecha, hora, medianoche } from "../comun/tiempo.js";

const PERIODOS = [
  ["24h", "Últimas 24 h"],
  ["hoy", "Hoy"],
  ["ayer", "Ayer"],
  ["7d", "Últimos 7 días"],
  ["30d", "Últimos 30 días"],
  ["otro", "Otro…"],
];
const SIN_ASIGNAR = "sin_asignar";
const DIA = 24 * 3600 * 1000;
const CIERRES = {
  sin_conexion: "Cortado: el sensor dejó de dar datos",
  calibracion: "Cortado por una calibración",
  recuperacion: "Fin aproximado",
};

/** Lo que se pide al panel. Sin `hasta`, el periodo llega hasta ahora. */
function limites(periodo, desde, hasta) {
  const ahora = Date.now();
  switch (periodo) {
    case "hoy":
      return { desde: medianoche(ahora) };
    case "ayer":
      return { desde: medianoche(ahora, -1), hasta: medianoche(ahora) };
    case "7d":
      return { desde: ahora - 7 * DIA };
    case "30d":
      return { desde: ahora - 30 * DIA };
    case "otro":
      return { desde: new Date(desde).getTime(), hasta: new Date(hasta).getTime() };
    default:
      return {};
  }
}

/** La hora, y también la fecha si no es del mismo día que `referencia`. */
const horaRespectoA = (ms, referencia) =>
  medianoche(ms) === medianoche(referencia) ? hora(ms) : `${fecha(ms)}, ${hora(ms)}`;

export async function montar(contenido) {
  await estilos("historico/historico.css");
  const url = new URLSearchParams(location.search);
  const lista = h("div", { class: "dias" });
  const pie = h("div", { class: "fila mas" });
  const cuerpo = h("div", { class: "pila" }, cargando());
  const lugar = h("div");
  const elegirPeriodo = selector(PERIODOS, url.get("periodo") ?? "24h");
  const desde = h("input", { type: "datetime-local", value: url.get("desde") ?? "" });
  const hasta = h("input", { type: "datetime-local", value: url.get("hasta") ?? "" });
  const [campoDesde, campoHasta] = [campo("Desde", desde), campo("Hasta", hasta)];
  const otro = h("div", { class: "otro" }, campoDesde, campoHasta);
  contenido.append(
    titulo("Histórico", "Cuándo hubo movimiento en cada habitación."),
    h("div", { class: "pila" }, h("div", { class: "filtros" }, lugar, campo("Periodo", elegirPeriodo), otro), cuerpo),
  );

  let habitaciones = [];
  let elegirHabitacion = null;
  const prepararHabitaciones = async () => {
    habitaciones = await pedir("/api/historico/habitaciones");
    const porNombre = new Intl.Collator("es", { numeric: true });
    habitaciones.sort((a, b) => b.activa - a.activa || porNombre.compare(a.nombre, b.nombre));
    elegirHabitacion = selector(
      [
        ["", "Todas"],
        ...habitaciones.filter((h) => h.activa).map((h) => [h.id, h.nombre]),
        [SIN_ASIGNAR, "Sin asignar"],
        ...habitaciones.filter((h) => !h.activa).map((h) => [h.id, `${h.nombre} (desactivada)`]),
      ],
      url.get("habitacion"),
      { onchange: () => cargar() },
    );
    lugar.replaceChildren(campo("Habitación", elegirHabitacion));
  };

  let vigente = null; // La última búsqueda: las respuestas de otras anteriores se ignoran.
  async function cargar() {
    const periodo = elegirPeriodo.value;
    otro.hidden = periodo !== "otro";
    campoDesde.senalar(null);
    campoHasta.senalar(null);
    if (periodo === "otro") {
      if (!desde.value || !hasta.value) return;
      if (new Date(desde.value) >= new Date(hasta.value)) {
        return campoHasta.senalar("El fin debe ser posterior al inicio");
      }
    }
    vigente?.abort();
    const esta = (vigente = new AbortController());
    cuerpo.replaceChildren(cargando());
    try {
      if (!elegirHabitacion) await prepararHabitaciones();
      const habitacion = elegirHabitacion.value;
      direccion({
        habitacion,
        periodo: periodo === "24h" ? null : periodo,
        desde: periodo === "otro" ? desde.value : null,
        hasta: periodo === "otro" ? hasta.value : null,
      });
      const consulta = {
        ...limites(periodo, desde.value, hasta.value),
        ...(habitacion === SIN_ASIGNAR ? { sin_asignar: true } : { habitacion }),
      };
      const primera = await pedir("/api/historico/eventos", { consulta, senal: esta.signal });
      // Los dos con el mismo final, para que cuenten lo mismo.
      const tramo = { desde: primera.desde, hasta: primera.hasta };
      const huecos =
        habitacion === SIN_ASIGNAR
          ? { huecos: [], recortados: false }
          : await pedir("/api/historico/huecos", { consulta: { ...consulta, ...tramo }, senal: esta.signal });
      if (esta !== vigente) return;
      mostrar(primera, huecos, { ...consulta, ...tramo }, consulta.hasta === undefined);
    } catch (error) {
      if (error.name === "AbortError" || esta !== vigente) return;
      cuerpo.replaceChildren(noDisponible(cargar, error.codigo === 503 ? "No disponible" : error.message));
    }
  }

  function mostrar(pagina, { huecos, recortados }, consulta, hastaAhora) {
    let eventos = pagina.eventos;
    let siguiente = pagina.siguiente;
    const ahora = pagina.hasta;
    const avisoRecorte =
      recortados && nota("Hubo tantos ratos sin datos que solo se muestran los más recientes. Elige un periodo más corto para verlos todos.");

    const pintar = () => {
      // Solo los huecos del tramo cargado: antes puede haber movimientos que aún no se ven.
      const limite = siguiente ? eventos.at(-1).inicio : -Infinity;
      const visibles = huecos.filter((h) => h.inicio >= limite);
      const filas = [...eventos.map((e) => [e.inicio, movimiento(e)]), ...visibles.map((h) => [h.inicio, hueco(h)])];
      filas.sort((a, b) => b[0] - a[0]);
      const dias = new Map();
      for (const [inicio, fila] of filas) {
        const clave = medianoche(inicio);
        if (!dias.has(clave)) dias.set(clave, []);
        dias.get(clave).push(fila);
      }
      lista.replaceChildren(
        ...[...dias].map(([clave, suyas]) => h("section", {}, h("h2", {}, dia(clave, Date.now())), h("ol", {}, suyas))),
      );
      pie.replaceChildren(...(siguiente ? [verMas] : []));
    };

    const nombre = (id) =>
      id === null ? "Sin asignar" : (habitaciones.find((h) => h.id === id)?.nombre ?? "Habitación desconocida");
    const rango = (inicio, fin, abierto) =>
      h("span", { class: "tiempo" }, `${hora(inicio)} – ${fin === null ? abierto : horaRespectoA(fin, inicio)}`);

    function movimiento(e) {
      const perdido = e.fin === null && !e.en_curso;
      const cuanto = e.fin !== null ? e.fin - e.inicio : e.en_curso && hastaAhora ? ahora - e.inicio : null;
      const senales = [
        e.estimado && "Empezó antes de esta hora",
        CIERRES[e.motivo_cierre],
        perdido && "Se perdió la señal: no se sabe cuándo terminó",
      ].filter(Boolean);
      return h(
        "li",
        {},
        icono("movimiento"),
        h("span", { class: "lugar" }, nombre(e.habitacion_id)),
        h("span", { class: "cuanto tiempo" }, cuanto !== null && duracion(cuanto)),
        h(
          "div",
          { class: "detalle tenue" },
          h("p", {}, rango(e.inicio, e.fin, e.en_curso ? "ahora" : "?"), " ", e.en_curso && etiqueta("En curso", "movimiento")),
          senales.map((texto) => h("p", {}, texto)),
        ),
      );
    }
    const hueco = (g) =>
      h(
        "li",
        { class: "hueco" },
        icono(g.tipo),
        h("span", { class: "lugar" }, `${textoEstado(g.tipo)} · ${nombre(g.habitacion_id)}`),
        h("span", { class: "cuanto tiempo" }, g.fin !== null ? duracion(g.fin - g.inicio) : hastaAhora && duracion(ahora - g.inicio)),
        h("div", { class: "detalle" }, rango(g.inicio, g.fin, "ahora")),
      );

    const error = h("p", { class: "mal", role: "alert" });
    const verMas = boton("Ver más", {
      onclick: async () => {
        error.textContent = "";
        try {
          const mas = await ocupado(verMas, "Cargando…", () =>
            pedir("/api/historico/eventos", { consulta: { ...consulta, cursor: siguiente } }),
          );
          eventos = eventos.concat(mas.eventos);
          siguiente = mas.siguiente;
          pintar();
        } catch (fallo) {
          error.textContent = fallo.message;
        }
      },
    });

    if (!eventos.length) {
      const texto = huecos.length
        ? "No hay movimientos en este periodo, pero hubo ratos sin datos."
        : "No hay movimientos en este periodo.";
      cuerpo.replaceChildren(vacio(texto, null, "historico"));
      if (!huecos.length) return;
    } else cuerpo.replaceChildren();
    pintar();
    if (avisoRecorte) cuerpo.append(avisoRecorte);
    cuerpo.append(lista, error, pie);
  }

  elegirPeriodo.addEventListener("change", () => {
    if (elegirPeriodo.value === "otro" && !desde.value) {
      const local = (ms) => new Date(ms - new Date(ms).getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
      desde.value = local(medianoche(Date.now(), -1));
      hasta.value = local(medianoche(Date.now()));
    }
    cargar();
  });
  for (const entrada of [desde, hasta]) entrada.addEventListener("change", cargar);
  await cargar();
}
