/** Marcas redondas que cubren los valores, para el eje vertical. */
export function ticks(values: number[], count = 4): number[] {
  const low = Math.min(...values);
  const high = Math.max(...values);
  const raw = (high - low || Math.abs(high) || 1) / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((n) => n * power).find((n) => n >= raw)!;
  const first = Math.floor(low / step);
  const last = Math.ceil(high / step);
  return Array.from({ length: Math.max(1, last - first) + 1 }, (_, i) => Number(((first + i) * step).toPrecision(12)));
}

/** Índices con etiqueta en el eje horizontal, siempre con el último, para que no se pisen. */
export function labelled(length: number, room: number): Set<number> {
  const every = Math.max(1, Math.ceil(length / Math.max(1, room)));
  return new Set(Array.from({ length }, (_, i) => i).filter((i) => (length - 1 - i) % every === 0));
}
