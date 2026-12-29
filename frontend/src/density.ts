export interface Point {
  u: number;
  v: number;
}

/**
 * Suma una campana gaussiana por punto en una cuadrícula de size × size.
 * `sigma` va en celdas. Los puntos fuera del radar no cuentan.
 */
export function density(points: Point[], size: number, sigma: number): Float32Array {
  const grid = new Float32Array(size * size);
  const reach = Math.ceil(sigma * 3);
  for (const { u, v } of points) {
    if (u < 0 || u >= 1 || v < 0 || v >= 1) continue;
    const cx = Math.floor(u * size);
    const cy = Math.floor(v * size);
    for (let y = Math.max(0, cy - reach); y <= Math.min(size - 1, cy + reach); y++) {
      for (let x = Math.max(0, cx - reach); x <= Math.min(size - 1, cx + reach); x++) {
        const distance = (x - cx) ** 2 + (y - cy) ** 2;
        grid[y * size + x]! += Math.exp(-distance / (2 * sigma * sigma));
      }
    }
  }
  return grid;
}

/**
 * Valor que se pinta con el color más intenso. Con muchos puntos se toma un percentil alto de las
 * celdas ocupadas: así un rato quieto en un sitio no apaga el resto del mapa.
 */
export function peak(grids: Float32Array[], quantile: number): number {
  const used = grids.flatMap((grid) => [...grid].filter((value) => value > 0.01)).sort((a, b) => a - b);
  return used[Math.min(used.length - 1, Math.floor(used.length * quantile))] ?? 1;
}

/** Una sola tonalidad: de violeta oscuro y transparente a casi blanco. */
const RAMP: [at: number, r: number, g: number, b: number, a: number][] = [
  [0, 92, 40, 140, 0],
  [0.12, 104, 46, 156, 130],
  [0.5, 172, 84, 214, 205],
  [1, 246, 214, 255, 245],
];

export function heatColor(value: number): [number, number, number, number] {
  const t = Math.min(1, Math.max(0, value));
  const next = RAMP.findIndex(([at]) => at >= t);
  if (next <= 0) return [RAMP[0]![1], RAMP[0]![2], RAMP[0]![3], RAMP[0]![4]];
  const [a, ...from] = RAMP[next - 1]!;
  const [b, ...to] = RAMP[next]!;
  const mix = (i: 0 | 1 | 2 | 3) => Math.round(from[i] + ((to[i] - from[i]) * (t - a)) / (b - a));
  return [mix(0), mix(1), mix(2), mix(3)];
}
