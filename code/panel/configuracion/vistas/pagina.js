// Habitaciones, sensores y en cuál está cada uno (CU-05).

import { pedir } from "../comun/api.js";
import { avisar, cargando, confirmar, etiqueta, formulario, noDisponible, nota, titulo, vacio } from "../comun/avisos.js";
import { boton, campo, h, selector } from "../comun/dom.js";
import { estilos } from "../comun/estilos.js";

const RAIZ = "/api/configuracion";
const USOS = [["deteccion", "Detección"], ["laboratorio", "Laboratorio"]];
const ANTENAS = [["integrada", "Integrada"], ["externa", "Externa"]];
const texto = (opciones, valor) => opciones.find(([v]) => v === valor)?.[1] ?? valor;
const porNombre = (a, b) => a.nombre.localeCompare(b.nombre, "es", { numeric: true });

export async function montar(contenido) {
  await estilos("configuracion/configuracion.css");
  const cuerpo = h("div", { class: "pila" }, cargando());
  contenido.append(titulo("Configuración", "Las habitaciones de la casa y los sensores que hay en cada una."), cuerpo);
  let casa;

  async function cargar() {
    try {
      casa = await pedir(RAIZ);
    } catch (error) {
      cuerpo.replaceChildren(noDisponible(cargar, error.codigo === 503 ? "No disponible" : error.message));
      return;
    }
    casa.habitaciones.sort(porNombre);
    casa.sensores.sort(porNombre);
    cuerpo.replaceChildren(...[sinRegistrar(), habitaciones(), sensores()].filter(Boolean));
  }
  /** Envía un cambio, vuelve a leer todo y lo cuenta. Si falla, el error llega a la ventana. */
  async function cambiar(metodo, ruta, datos, hecho) {
    await pedir(RAIZ + ruta, { metodo, datos });
    await cargar();
    avisar(hecho);
  }
  /** Una acción sin ventana propia: si falla, se avisa y se vuelve a leer. */
  const directo = (...cambio) => cambiar(...cambio).catch((error) => (avisar(error.message), cargar()));

  const habitacionDe = (id) => casa.habitaciones.find((h) => h.id === id);
  const deHabitacion = (id) => casa.sensores.filter((s) => s.habitacion_id === id);
  const activas = () => casa.habitaciones.filter((h) => h.activa);

  // --- Sin registrar ---
  function sinRegistrar() {
    if (casa.no_registrados === null) {
      return nota("No se puede comprobar si hay sensores sin registrar. El resto funciona con normalidad.", { dibujo: "desconocido" });
    }
    if (!casa.no_registrados.length) return null;
    return seccion("Sin registrar", null, casa.no_registrados.map((s) =>
      h("li", { class: "tarjeta" },
        h("div", {}, h("h3", {}, s.id), h("p", { class: "tenue" }, s.conectado ? "Conectado y enviando datos" : "Ahora no está conectado")),
        h("div", { class: "acciones" }, boton("Registrar", { icono: "anadir", clase: "sencillo", "aria-label": `Registrar ${s.id}`, onclick: () => editarSensor(null, s.id) })),
      ),
    ), "Sensores que han enviado datos, pero no se sabe dónde están.");
  }

  // --- Habitaciones ---
  function habitaciones() {
    const nueva = boton("Añadir habitación", { icono: "anadir", onclick: () => editarHabitacion() });
    const fichas = activas().map((hab) => {
      const suyos = deHabitacion(hab.id);
      return h("li", { class: "tarjeta" },
        h("div", {}, h("h3", {}, hab.nombre), h("p", { class: "tenue" }, suyos.length ? suyos.map((s) => s.nombre).join(", ") : "Sin sensor")),
        h("div", { class: "acciones" },
          boton("Cambiar el nombre", { clase: "sencillo", "aria-label": `Cambiar el nombre de ${hab.nombre}`, onclick: () => editarHabitacion(hab) }),
          boton("Desactivar", { clase: "sencillo", "aria-label": `Desactivar ${hab.nombre}`, onclick: () => desactivarHabitacion(hab, suyos) }),
        ),
      );
    });
    const guardadas = casa.habitaciones.filter((h) => !h.activa).map((hab) =>
      h("li", { class: "tarjeta" }, h("h3", {}, hab.nombre),
        h("div", { class: "acciones" }, boton("Activar", { clase: "sencillo", "aria-label": `Activar ${hab.nombre}`,
          onclick: () => directo("PATCH", `/habitaciones/${hab.id}`, { activa: true }, `«${hab.nombre}» activada`) }))));
    return seccion("Habitaciones", nueva, fichas, "Todavía no hay habitaciones. Añade la primera.", desactivados("Habitaciones desactivadas", guardadas));
  }
  function editarHabitacion(hab) {
    const nombre = campo("Nombre", h("input", { maxlength: 60, autocomplete: "off", value: hab?.nombre ?? "" }));
    formulario(hab ? "Cambiar el nombre" : "Añadir habitación", nombre, "Guardar", "Guardando…", async () => {
      const valor = nombre.entrada.value.trim();
      if (!valor) return nombre.senalar("Escribe un nombre"), false;
      await enCampo(nombre, () =>
        hab
          ? cambiar("PATCH", `/habitaciones/${hab.id}`, { nombre: valor }, "Nombre cambiado")
          : cambiar("POST", "/habitaciones", { nombre: valor }, `«${valor}» añadida`),
      );
    });
  }
  function desactivarHabitacion(hab, suyos) {
    const accion = () => cambiar("PATCH", `/habitaciones/${hab.id}`, { activa: false }, `«${hab.nombre}» desactivada`);
    if (!suyos.length) return accion().catch((error) => avisar(error.message));
    const cuales = suyos.map((s) => `«${s.nombre}»`).join(", ");
    confirmar(`¿Desactivar «${hab.nombre}»?`,
      `${cuales} ${suyos.length > 1 ? "se quedarán" : "se quedará"} sin habitación, y esta dejará de verse en Estado. Lo registrado hasta ahora se conserva en el histórico.`,
      "Desactivar", "Desactivando…", accion);
  }

  // --- Sensores ---
  function sensores() {
    const nuevo = boton("Registrar sensor", { icono: "anadir", onclick: () => editarSensor(null, "") });
    const fichas = casa.sensores.filter((s) => s.activo).map((s) =>
      h("li", { class: "tarjeta" },
        h("div", { class: "formulario" },
          h("div", {}, h("h3", {}, s.nombre), h("p", { class: "tenue numero" }, s.id)),
          h("p", {}, habitacionDe(s.habitacion_id)?.nombre ?? "Sin habitación"),
          h("div", { class: "fila" }, etiqueta(texto(USOS, s.uso)), etiqueta(`Antena ${texto(ANTENAS, s.antena).toLowerCase()}`)),
        ),
        h("div", { class: "acciones" },
          boton("Editar", { clase: "sencillo", "aria-label": `Editar ${s.nombre}`, onclick: () => editarSensor(s) }),
          boton(s.habitacion_id === null ? "Asignar" : "Cambiar de habitación", { clase: "sencillo", "aria-label": `Elegir la habitación de ${s.nombre}`, onclick: () => asignar(s) }),
          boton("Desactivar", { clase: "sencillo", "aria-label": `Desactivar ${s.nombre}`, onclick: () => desactivarSensor(s) }),
        ),
      ));
    const guardados = casa.sensores.filter((s) => !s.activo).map((s) =>
      h("li", { class: "tarjeta" }, h("div", {}, h("h3", {}, s.nombre), h("p", { class: "tenue numero" }, s.id)),
        h("div", { class: "acciones" }, boton("Activar", { clase: "sencillo", "aria-label": `Activar ${s.nombre}`,
          onclick: () => directo("PATCH", `/sensores/${encodeURIComponent(s.id)}`, { activo: true }, `«${s.nombre}» activado`) }))));
    return seccion("Sensores", nuevo, fichas, "Todavía no hay sensores registrados.", desactivados("Sensores desactivados", guardados));
  }
  /** Con `sensor` se edita; sin él se registra uno nuevo, con el identificador que se dé. */
  function editarSensor(sensor, id = "") {
    const identificador = campo("Identificador", h("input", { maxlength: 32, autocomplete: "off", autocapitalize: "none", spellcheck: "false", value: id, readonly: id !== "" }),
      id ? null : "El que lleva la placa, por ejemplo c6-1.");
    const nombre = campo("Nombre", h("input", { maxlength: 60, autocomplete: "off", value: sensor?.nombre ?? "" }), "Para reconocerlo, por ejemplo «Mesa del salón».");
    const uso = campo("Uso", selector(USOS, sensor?.uso ?? "deteccion"), "«Laboratorio» es para la placa que envía la señal en bruto.");
    const antena = campo("Antena", selector(ANTENAS, sensor?.antena ?? "integrada"));
    const habitacion = campo("Habitación", selector([["", "Ninguna por ahora"], ...activas().map((h) => [h.id, h.nombre])], ""));
    let registrado = false; // Si falla solo la asignación, no hay que registrarlo otra vez.
    formulario(sensor ? `Editar «${sensor.nombre}»` : "Registrar sensor",
      sensor ? [nombre, uso, antena] : [identificador, nombre, uso, antena, habitacion], "Guardar", "Guardando…", async () => {
        const datos = { nombre: nombre.entrada.value.trim(), uso: uso.entrada.value, antena: antena.entrada.value };
        if (!sensor && !identificador.entrada.value.trim()) return identificador.senalar("Escribe el identificador"), false;
        if (!datos.nombre) return nombre.senalar("Escribe un nombre"), false;
        if (sensor) return cambiar("PATCH", `/sensores/${encodeURIComponent(sensor.id)}`, datos, "Sensor guardado");
        const suyo = identificador.entrada.value.trim();
        if (!registrado) {
          await enCampo(identificador, () => pedir(`${RAIZ}/sensores`, { metodo: "POST", datos: { id: suyo, ...datos } }));
          registrado = true;
          await cargar();
        }
        if (habitacion.entrada.value) {
          await pedir(`${RAIZ}/sensores/${encodeURIComponent(suyo)}/asignacion`, { metodo: "PUT", datos: { habitacion_id: Number(habitacion.entrada.value) } });
          await cargar();
        }
        avisar(`«${datos.nombre}» registrado`);
      });
  }
  async function asignar(sensor) {
    const libres = activas().filter((h) => h.id !== sensor.habitacion_id);
    const actual = habitacionDe(sensor.habitacion_id);
    if (!libres.length) return avisar(actual ? "No hay otra habitación. Añádela primero." : "Primero añade una habitación");
    const habitacion = campo("Habitación", selector(libres.map((h) => [h.id, h.nombre]), libres[0].id));
    const enviar = (trasladar) => {
      const destino = habitacionDe(Number(habitacion.entrada.value));
      return cambiar("PUT", `/sensores/${encodeURIComponent(sensor.id)}/asignacion`, { habitacion_id: destino.id, trasladar }, `«${sensor.nombre}» está ahora en «${destino.nombre}»`);
    };
    // Cada ventana espera a que se cierre la anterior.
    const resultado = await formulario(`¿Dónde está «${sensor.nombre}»?`, habitacion, "Guardar", "Guardando…", async () => {
      try {
        await enviar(false);
      } catch (error) {
        if (error.datos?.confirmar === "trasladar") return "trasladar";
        throw error;
      }
    });
    if (resultado !== "trasladar") return;
    const destino = habitacionDe(Number(habitacion.entrada.value));
    confirmar(`¿Trasladar «${sensor.nombre}»?`,
      `Ahora está en «${actual?.nombre ?? "otra habitación"}». Desde este momento sus movimientos contarán para «${destino.nombre}»; los anteriores siguen donde estaban.`,
      "Trasladar", "Trasladando…", () => enviar(true));
  }
  function desactivarSensor(sensor) {
    const accion = () => cambiar("PATCH", `/sensores/${encodeURIComponent(sensor.id)}`, { activo: false }, `«${sensor.nombre}» desactivado`);
    const suya = habitacionDe(sensor.habitacion_id);
    if (!suya) return accion().catch((error) => avisar(error.message));
    const solo = deHabitacion(suya.id).length === 1;
    confirmar(`¿Desactivar «${sensor.nombre}»?`,
      `Está en «${suya.nombre}», que ${solo ? "se quedará sin sensor y dejará de verse en Estado" : "seguirá con sus otros sensores"}. Lo registrado hasta ahora se conserva.`,
      "Desactivar", "Desactivando…", accion);
  }

  await cargar();
}

/** Los rechazos por el valor escrito se señalan junto a su campo. */
async function enCampo(cual, accion) {
  try {
    return await accion();
  } catch (error) {
    if (![409, 422].includes(error.codigo)) throw error;
    cual.senalar(error.message);
    throw Object.assign(new Error(""), { codigo: error.codigo });
  }
}

function seccion(nombre, accion, fichas, explicacion, pie) {
  const hay = fichas.length > 0;
  return h("section", { class: "seccion" },
    h("div", { class: "fila entre" }, h("h2", {}, nombre), accion),
    hay && nombre === "Sin registrar" && h("p", { class: "tenue" }, explicacion),
    hay ? h("ul", { class: "casa" }, fichas) : vacio(explicacion),
    pie);
}
const desactivados = (nombre, fichas) =>
  fichas.length > 0 && h("details", { class: "plegado" }, h("summary", {}, `${nombre} (${fichas.length})`), h("ul", { class: "casa" }, fichas));
