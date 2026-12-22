// Se ejecuta antes de dibujar la página, para que no cambie de color al cargar.
(() => {
  const oscuro = matchMedia("(prefers-color-scheme: dark)");
  const guardado = () => {
    try {
      return localStorage.getItem("tema");
    } catch {
      return null; // El navegador no deja guardar nada.
    }
  };
  const poner = () => {
    const tema = guardado() ?? (oscuro.matches ? "oscuro" : "claro");
    document.documentElement.dataset.tema = tema;
    dispatchEvent(new CustomEvent("tema", { detail: tema }));
  };
  window.cambiarTema = () => {
    const nuevo = document.documentElement.dataset.tema === "oscuro" ? "claro" : "oscuro";
    try {
      localStorage.setItem("tema", nuevo);
    } catch {
      document.documentElement.dataset.tema = nuevo;
      dispatchEvent(new CustomEvent("tema", { detail: nuevo }));
      return;
    }
    poner();
  };
  oscuro.addEventListener("change", poner);
  addEventListener("storage", (e) => e.key === "tema" && poner());
  poner();
})();
