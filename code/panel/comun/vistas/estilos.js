/** Carga los estilos propios de una sección y espera, para que nada se mueva al llegar. */
export function estilos(ruta) {
  return new Promise((resolver) => {
    const enlace = document.createElement("link");
    enlace.rel = "stylesheet";
    enlace.href = `/recursos/${ruta}`;
    // Sin sus estilos la página es menos cómoda, pero se puede usar.
    enlace.onload = enlace.onerror = resolver;
    document.head.append(enlace);
  });
}
