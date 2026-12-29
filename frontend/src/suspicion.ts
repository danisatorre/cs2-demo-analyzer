import type { Moment, Reaction, Signal } from "./api";
import { oneDecimal, percent } from "./format";

const degrees = (value: number) => `${oneDecimal(value)}°`;

/** Qué mide cada señal, cómo se lee su valor y qué es lo corriente (mediana o media de 10 partidas reales). */
const SIGNALS: Record<string, { title: string; about: string; value: (v: number) => string; usual: string; unit: string }> = {
  snap: {
    title: "Giros de golpe",
    about: "La mira salta de lejos a clavada en el rival en 31 ms, justo antes de disparar.",
    value: percent,
    usual: "0,5 %",
    unit: "enfrentamientos",
  },
  reaction: {
    title: "Tiempo de reacción",
    about: "Mediana desde que el rival aparece en pantalla hasta el primer disparo.",
    value: (v) => `${Math.round(v)} ms`,
    usual: "453 ms",
    unit: "reacciones",
  },
  tracking: {
    title: "Seguir a través de paredes",
    about: "La mira acompaña a un rival en movimiento que no se ve.",
    value: (v) => `${oneDecimal(v * 10)} cada 10 min`,
    usual: "0,3 cada 10 min",
    unit: "minutos con vida",
  },
  recoil: {
    title: "Retroceso repetido",
    about: "Cuánto varía la mira entre sus ráfagas. Un programa las repite casi iguales.",
    value: degrees,
    usual: "2,8°",
    unit: "ráfagas",
  },
  blind_kills: {
    title: "Kills sin ver al rival",
    about: "A través de humo, de una pared o estando cegado.",
    value: percent,
    usual: "8 %",
    unit: "kills",
  },
  headshots: {
    title: "Headshots",
    about: "Kills con headshot, sin contar francotiradores. Pesa poco.",
    value: percent,
    usual: "49 %",
    unit: "kills",
  },
};

export function describeSignal(signal: Signal) {
  const { value, ...text } = SIGNALS[signal.rule]!;
  return { ...text, value: value(signal.value) };
}

export function describeMoment({ rule, value, rival }: Moment): string {
  const who = rival ?? "un rival";
  switch (rule) {
    case "snap":
      return `Giro de golpe hacia ${who}`;
    case "reaction":
      return `Dispara a ${who} ${Math.round(value!)} ms después de verle aparecer`;
    case "tracking":
      return `Sigue a ${who} a través de una pared durante ${oneDecimal(value!)} s`;
    case "blind_kill":
      return `Mata a ${who} estando cegado`;
    case "smoke_kill":
      return `Mata a ${who} a través del humo`;
    default:
      return `Mata a ${who} atravesando una pared u otro obstáculo`;
  }
}

/** Color y palabra del tiempo de reacción: el color nunca es la única pista. */
export function reactionLevel(reaction: Reaction | null): { tone: "good" | "bad" | "unknown"; word: string } {
  if (reaction?.level === "low") return { tone: "bad", word: "muy bajo" };
  if (reaction?.level === "normal") return { tone: "good", word: "normal" };
  return { tone: "unknown", word: reaction ? "pocos datos" : "sin datos" };
}

export function scoreLevel(score: number | null): string {
  if (score === null) return "Muestra insuficiente";
  if (score >= 50) return "Muy inusual";
  return score >= 20 ? "Conviene revisar" : "Dentro de lo normal";
}
