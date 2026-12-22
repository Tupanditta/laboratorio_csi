// Fechas, horas y duraciones (interfaz.md, sección 2.4). Zona horaria del dispositivo.

const SEGUNDO = 1000;
const MINUTO = 60 * SEGUNDO;
const HORA = 60 * MINUTO;
const DIA = 24 * HORA;

export function duracion(ms) {
  ms = Math.max(0, ms);
  if (ms < MINUTO) return `${Math.floor(ms / SEGUNDO)} s`;
  if (ms < HORA) return `${Math.floor(ms / MINUTO)} min`;
  if (ms < DIA) {
    const minutos = Math.floor((ms % HORA) / MINUTO);
    return `${Math.floor(ms / HORA)} h${minutos ? ` ${minutos} min` : ""}`;
  }
  const dias = Math.floor(ms / DIA);
  return `${dias} ${dias === 1 ? "día" : "días"}`;
}

/** Con minutos y segundos, para lo que se mide mientras ocurre: `1:05` o `1:02:09`. */
export function cronometro(ms) {
  const s = Math.max(0, Math.floor(ms / SEGUNDO));
  const dos = (n) => String(n).padStart(2, "0");
  const horas = Math.floor(s / 3600);
  const minutos = Math.floor(s / 60) % 60;
  return horas ? `${horas}:${dos(minutos)}:${dos(s % 60)}` : `${minutos}:${dos(s % 60)}`;
}

const formato = (opciones) => {
  const f = new Intl.DateTimeFormat("es-ES", { hourCycle: "h23", ...opciones });
  return (ms) => f.format(ms);
};
export const hora = formato({ hour: "2-digit", minute: "2-digit" });
export const horaExacta = formato({ hour: "2-digit", minute: "2-digit", second: "2-digit" });
export const fecha = formato({ day: "numeric", month: "short", year: "numeric" });
export const fechaHora = formato({ day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
const diaLargo = formato({ weekday: "long", day: "numeric", month: "long" });
const diaLargoConAno = formato({ weekday: "long", day: "numeric", month: "long", year: "numeric" });

export function medianoche(ms, dias = 0) {
  const d = new Date(ms);
  // Con la fecha y no restando 24 h: hay días de 23 y de 25 horas.
  return new Date(d.getFullYear(), d.getMonth(), d.getDate() + dias).getTime();
}

export function dia(ms, ahora) {
  const suyo = medianoche(ms);
  const largo = (new Date(ms).getFullYear() === new Date(ahora).getFullYear() ? diaLargo : diaLargoConAno)(ms);
  if (suyo === medianoche(ahora)) return `Hoy, ${largo}`;
  if (suyo === medianoche(ahora, -1)) return `Ayer, ${largo}`;
  return largo[0].toUpperCase() + largo.slice(1);
}

/** La hora del servidor, aunque el reloj del dispositivo esté mal. */
export class Reloj {
  #desfase = 0;
  poner(horaServidor) {
    this.#desfase = horaServidor - Date.now();
  }
  get ahora() {
    return Date.now() + this.#desfase;
  }
}
