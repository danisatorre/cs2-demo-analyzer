import type { AdvicePoint } from "./api";

interface Rule {
  title: (detail: string) => string;
  /** Completa la frase «8 de 14 …». */
  fact: (detail: string) => string;
  tip: string;
}

/** Los textos de cada regla de `metrics/advice.py`. */
const RULES: Record<string, Rule> = {
  opening_death: {
    title: () => "Primera baja de la ronda",
    fact: () => "rondas siendo la primera muerte",
    tip: "Al principio de la ronda, espera a un compañero o usa una flash antes de asomarte.",
  },
  no_damage: {
    title: () => "Rondas sin hacer daño",
    fact: () => "rondas sin dañar a ningún rival",
    tip: "Mira en la repetición si llegaste tarde a la acción o si moriste antes de disparar.",
  },
  alone: {
    title: () => "Muertes lejos del equipo",
    fact: () => "muertes con el compañero más cercano a más de 20 m",
    tip: "Muévete a una distancia desde la que un compañero pueda responder si caes.",
  },
  no_trade: {
    title: () => "Compañeros cercanos sin vengar",
    fact: () => "muertes de un compañero a menos de 15 m sin que nadie matara al autor en 5 s",
    tip: "Cuando un compañero entre delante, síguelo de cerca con el arma preparada hacia el mismo ángulo.",
  },
  blind: {
    title: () => "Muertes con ceguera",
    fact: () => "muertes durante el efecto de una flash",
    tip: "Si te ciegan, retrocede a cubierto en vez de mantener el ángulo.",
  },
  snipers: {
    title: () => "Muertes contra francotiradores",
    fact: () => "muertes por AWP, SSG 08 o automáticos",
    tip: "No repitas ángulos largos cuando sepas que hay un francotirador: usa humo o flash, o cambia de ruta.",
  },
  same_spot: {
    title: () => "Muertes en la misma zona",
    fact: () => "muertes en una zona de 6 m que se repite con el mismo bando",
    tip: "Cambia de posición entre rondas: los rivales ya esperan a alguien ahí.",
  },
  distance: {
    title: (detail) => `Duelos a ${metres(detail)}`,
    fact: (detail) => `duelos perdidos a ${metres(detail)}`,
    tip: "Evita buscar duelos a esa distancia, o elige un arma pensada para ella.",
  },
  wasted_flash: {
    title: () => "Flashes que no ciegan a nadie",
    fact: () => "flashes sin cegar a ningún rival",
    tip: "Lánzalas justo antes de que alguien del equipo entre, y por encima o de rebote para que no se vean venir.",
  },
  mate_flash: {
    title: () => "Flashes que ciegan al equipo",
    fact: () => "flashes que cegaron a un compañero 1 s o más",
    tip: "Avisa antes de lanzarla y comprueba quién está mirando hacia ese lado.",
  },
  no_utility: {
    title: () => "Compras completas sin granadas",
    fact: () => "rondas con compra completa sin lanzar ninguna granada",
    tip: "Reserva dinero para una o dos granadas y úsalas antes del primer duelo.",
  },
  underbuy: {
    title: () => "Compra por debajo del equipo",
    fact: () => "rondas sin compra completa, con dinero para ella, cuando el equipo sí la llevaba",
    tip: "Si el equipo compra y te llega el dinero, compra también fusil, chaleco y casco.",
  },
};

const metres = (band: string) => (band === "30+ m" ? "30 m o más" : band.replace(/^(\d+)-(\d+) m$/, "$1–$2 m"));

export function describe(point: AdvicePoint) {
  const rule = RULES[point.rule];
  const detail = point.detail ?? "";
  if (!rule) return { title: point.rule, fact: `${point.cases} de ${point.chances}`, tip: "" };
  return { title: rule.title(detail), fact: `${point.cases} de ${point.chances} ${rule.fact(detail)}`, tip: rule.tip };
}
