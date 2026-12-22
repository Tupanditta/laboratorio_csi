// Peticiones al panel y datos en directo.

const CORTE_MS = 10_000; // Sin recibir nada, se da por cortado aunque parezca abierto.
const REINTENTAR_MS = 3000;

export class ErrorPanel extends Error {
  constructor(codigo, detalle, datos = {}) {
    super(detalle);
    this.codigo = codigo; // 0: no se ha podido hablar con el panel.
    this.datos = datos;
  }
}

export function irAEntrar() {
  location.replace(`/entrar?ir=${encodeURIComponent(location.pathname + location.search)}`);
  return new Promise(() => {}); // La página se va: nada de lo que siga debe ejecutarse.
}

export async function pedir(ruta, { metodo = "GET", datos, consulta, senal, entrando = false } = {}) {
  const url = new URL(ruta, location.origin);
  for (const [nombre, valor] of Object.entries(consulta ?? {})) {
    for (const uno of [valor].flat()) {
      if (uno !== null && uno !== undefined && uno !== "") url.searchParams.append(nombre, uno);
    }
  }
  let respuesta;
  try {
    respuesta = await fetch(url, {
      method: metodo,
      signal: senal,
      headers: datos === undefined ? {} : { "Content-Type": "application/json" },
      body: datos === undefined ? undefined : JSON.stringify(datos),
    });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new ErrorPanel(0, "Sin conexión con el panel");
  }
  if (respuesta.status === 401 && !entrando) return irAEntrar();
  const cuerpo = respuesta.status === 204 ? null : await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) {
    const detalle = typeof cuerpo?.detail === "string" ? cuerpo.detail : "No se ha podido completar";
    throw new ErrorPanel(respuesta.status, detalle, cuerpo ?? {});
  }
  return cuerpo;
}

/**
 * Sigue un flujo en directo y reconecta solo. `alCambiar(true|false)` dice si hay conexión.
 * Mientras la página no se ve se cierra, para no hacer trabajar al servidor en balde.
 * Devuelve la función que lo termina.
 */
export function seguir(ruta, manejadores, alCambiar) {
  let fuente = null;
  let plazo = null;
  let conectado = null;
  let terminado = false;

  const decir = (valor) => {
    if (valor !== conectado) alCambiar((conectado = valor));
  };
  const cerrar = () => {
    clearTimeout(plazo);
    fuente?.close();
    fuente = null;
  };
  const cortado = () => {
    decir(false);
    abrir();
  };
  const abrir = () => {
    cerrar();
    if (terminado || document.hidden) return;
    const esta = (fuente = new EventSource(ruta));
    plazo = setTimeout(cortado, CORTE_MS);
    for (const [tipo, atender] of Object.entries(manejadores)) {
      esta.addEventListener(tipo, (evento) => {
        clearTimeout(plazo);
        plazo = setTimeout(cortado, CORTE_MS);
        decir(true);
        atender(JSON.parse(evento.data));
      });
    }
    esta.addEventListener("error", async () => {
      if (esta !== fuente) return;
      decir(false);
      if (esta.readyState !== EventSource.CLOSED) return; // Reconecta el navegador.
      cerrar();
      plazo = setTimeout(abrir, REINTENTAR_MS);
      // Un flujo no dice por qué se ha rechazado: si es la sesión, esto lleva a la entrada.
      await pedir("/api/acceso/yo").catch(() => {});
    });
  };
  const alVerse = () => (document.hidden ? cerrar() : abrir());
  document.addEventListener("visibilitychange", alVerse);
  addEventListener("pagehide", cerrar);
  addEventListener("pageshow", (e) => e.persisted && abrir());
  abrir();
  return () => {
    terminado = true;
    document.removeEventListener("visibilitychange", alVerse);
    cerrar();
  };
}

/** Repite una consulta mientras la página se ve. Devuelve la función que lo termina. */
export function repetir(consultar, cada) {
  let plazo = null;
  let terminado = false;
  const vuelta = async () => {
    clearTimeout(plazo);
    if (terminado || document.hidden) return;
    await consultar();
    clearTimeout(plazo);
    if (!terminado) plazo = setTimeout(vuelta, cada);
  };
  document.addEventListener("visibilitychange", vuelta);
  vuelta();
  return () => {
    terminado = true;
    clearTimeout(plazo);
    document.removeEventListener("visibilitychange", vuelta);
  };
}
