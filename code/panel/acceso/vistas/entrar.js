import { pedir } from "../comun/api.js";

const buscar = (id) => document.getElementById(id);
const [nombre, contrasena, ver, mal, enviar] = ["nombre", "contrasena", "ver", "mal", "enviar"].map(buscar);

/** La página que se había pedido, solo si es de este mismo panel. */
function destino() {
  try {
    const url = new URL(new URLSearchParams(location.search).get("ir") ?? "/", location.origin);
    if (url.origin === location.origin && url.pathname !== "/entrar") return url.pathname + url.search;
  } catch {
    // Una dirección mal escrita: se va al inicio.
  }
  return "/";
}

ver.addEventListener("click", () => {
  const mostrar = contrasena.type === "password";
  contrasena.type = mostrar ? "text" : "password";
  ver.setAttribute("aria-pressed", String(mostrar));
  ver.querySelector("use").setAttribute("href", `/recursos/comun/iconos.svg#${mostrar ? "no_ver" : "ver"}`);
});

buscar("entrar").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  if (enviar.disabled) return;
  mal.textContent = "";
  if (!nombre.value.trim() || !contrasena.value) {
    mal.textContent = "Escribe el usuario y la contraseña";
    (nombre.value.trim() ? contrasena : nombre).focus();
    return;
  }
  enviar.disabled = true;
  enviar.textContent = "Entrando…";
  try {
    const datos = { nombre: nombre.value.trim(), contrasena: contrasena.value };
    await pedir("/api/acceso/entrar", { metodo: "POST", datos, entrando: true });
    location.replace(destino());
    return;
  } catch (error) {
    mal.textContent = error.message;
    contrasena.value = "";
    contrasena.focus();
  }
  enviar.disabled = false;
  enviar.textContent = "Entrar";
});

// Al llegar desde un enlace de otro sitio, el navegador no envía la sesión la primera vez.
pedir("/api/acceso/yo", { entrando: true }).then(() => location.replace(destino()), () => {});
