import { pedir } from "../comun/api.js";
import { cargando, etiqueta, noDisponible, nota, ocupado, titulo, vacio } from "../comun/avisos.js";
import { campo, h, selector } from "../comun/dom.js";
import { avisoDeGrabacion } from "../comun/grabacion.js";
import { casillas, leerCarpetas } from "./carpetas.js";
import { camposDescriptivos, MODOS, RAIZ, RECUERDA, volver } from "./comun.js";

export async function mostrar(contenido, url) {
  const cuerpo = h("div", {}, cargando());
  let puede = true;
  const motivo = nota("El módulo de grabación no funciona, así que ahora no se puede grabar.", { dibujo: "desconocido", hidden: true });
  const enviar = h("button", { class: "boton principal" }, "Empezar a grabar");
  contenido.append(
    volver(),
    titulo("Nueva sesión", "Se guarda todo lo que llegue de los sensores elegidos hasta que la detengas."),
    avisoDeGrabacion((grabacion) => {
      const grabando = Boolean(grabacion?.estado?.sesion_id);
      motivo.hidden = Boolean(grabacion?.disponible);
      puede = Boolean(grabacion?.disponible) && !grabando;
      if (!enviar.dataset.ocupado) enviar.disabled = !puede;
    }),
    h("div", { class: "pila estrecho" }, motivo, cuerpo),
  );

  async function cargar() {
    let casa;
    let vistos;
    let conocidas;
    let carpetas;
    try {
      [casa, vistos, conocidas, { carpetas }] = await Promise.all([
        pedir("/api/configuracion"),
        pedir("/api/laboratorio").catch(() => null), // Sin él no se sabe cuáles están conectados.
        pedir(`${RAIZ}/etiquetas`).catch(() => []),
        leerCarpetas().catch(() => ({ carpetas: [] })),
      ]);
    } catch (error) {
      return cuerpo.replaceChildren(noDisponible(cargar, "No se pueden leer los sensores registrados."));
    }
    const sensores = casa.sensores.filter((s) => s.activo);
    if (!sensores.length) {
      return cuerpo.replaceChildren(vacio("Antes de grabar hay que registrar algún sensor.", h("a", { class: "boton", href: "/configuracion" }, "Ir a Configuración"), "sensor"));
    }
    const conectado = (id) => vistos?.sensores.find((s) => s.id === id)?.estado?.conectado === true;
    const habitacion = (id) => casa.habitaciones.find((h) => h.id === id)?.nombre ?? "Sin habitación";
    const descriptivos = camposDescriptivos(conocidas);
    const enCarpetas = casillas(carpetas, (id) => String(id) === url.get("carpeta"));
    const sinCsi = nota("Ninguno de los sensores elegidos es de laboratorio: la sesión no tendrá la señal en bruto y no se podrá volver a analizar.", { clase: "discreta" });
    const malSensores = h("p", { class: "mal", role: "alert" });
    const mal = h("p", { class: "mal", role: "alert" });

    const filas = sensores.map((s) => {
      const casilla = h("input", { type: "checkbox", checked: s.id === url.get("sensor"), onchange: () => actualizar() });
      const modo = campo("Modo", selector(MODOS, "router"));
      const distancia = campo("Distancia al router, en metros (opcional)", h("input", { inputmode: "decimal", autocomplete: "off", maxlength: 6 }));
      const opciones = h("div", { class: "opciones" }, modo, distancia);
      const nodo = h("div", { class: "tarjeta sensor" },
        h("label", { class: "marca-sensor" }, casilla,
          h("span", { class: "fila entre" },
            h("span", {}, h("strong", {}, s.nombre), h("br"), h("span", { class: "tenue" }, `${habitacion(s.habitacion_id)} · antena ${s.antena} · ${s.id}`)),
            h("span", { class: "fila" }, s.uso === "laboratorio" && etiqueta("Laboratorio"), vistos && !conectado(s.id) && etiqueta("Sin conexión", "discreta")))),
        opciones);
      return { sensor: s, casilla, modo, distancia, opciones, nodo };
    });
    const actualizar = () => {
      malSensores.textContent = "";
      const elegidas = filas.filter((f) => f.casilla.checked);
      for (const fila of filas) fila.opciones.hidden = !fila.casilla.checked;
      sinCsi.hidden = !elegidas.length || elegidas.some((f) => f.sensor.uso === "laboratorio");
    };
    actualizar();

    const formulario = h("form", {
      class: "formulario", novalidate: true,
      onsubmit: async (evento) => {
        evento.preventDefault();
        if (enviar.disabled) return;
        mal.textContent = "";
        const datos = descriptivos.leer();
        if (!datos) return;
        const elegidas = filas.filter((f) => f.casilla.checked);
        if (!elegidas.length) {
          malSensores.textContent = "Elige al menos un sensor";
          return filas[0].casilla.focus();
        }
        datos.carpetas = enCarpetas.filas.filter((f) => f.casilla.checked).map((f) => f.carpeta.id);
        datos.sensores = [];
        for (const { sensor, modo, distancia } of elegidas) {
          const escrito = distancia.entrada.value.trim().replace(",", ".");
          const metros = escrito === "" ? null : Number(escrito);
          if (metros !== null && !(metros > 0 && metros <= 100)) return distancia.senalar("Escribe un número entre 0 y 100, como 3,5");
          datos.sensores.push({ id: sensor.id, modo: modo.entrada.value, distancia_m: metros });
        }
        enviar.dataset.ocupado = "1";
        try {
          const { id } = await ocupado(enviar, "Empezando…", () => pedir(RAIZ, { metodo: "POST", datos }));
          location.assign(`/sesiones?sesion=${id}`);
        } catch (error) {
          mal.textContent = error.message;
          enviar.disabled = !puede;
        } finally {
          delete enviar.dataset.ocupado;
        }
      },
    },
      nota(RECUERDA),
      ...descriptivos.nodos,
      carpetas.length > 0 && h("fieldset", { class: "campo" }, h("legend", {}, "Carpetas (opcional)"), enCarpetas.nodo),
      h("fieldset", { class: "campo" }, h("legend", {}, "Sensores"), filas.map((f) => f.nodo), malSensores),
      sinCsi, mal,
      h("div", { class: "acciones" }, h("a", { class: "boton", href: "/sesiones" }, "Cancelar"), enviar));
    cuerpo.replaceChildren(formulario);
  }
  await cargar();
}
