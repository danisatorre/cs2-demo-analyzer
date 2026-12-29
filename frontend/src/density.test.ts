import { expect, test } from "vitest";
import { density, heatColor, peak } from "./density";

test("la densidad es mayor donde se repiten los puntos", () => {
  const grid = density([{ u: 0.5, v: 0.5 }, { u: 0.5, v: 0.5 }, { u: 0.1, v: 0.1 }], 20, 1);
  expect(grid[10 * 20 + 10]).toBeCloseTo(2);
  expect(grid[2 * 20 + 2]).toBeCloseTo(1);
  expect(grid[19 * 20]).toBe(0);
});

test("los puntos fuera del radar no cuentan y los del borde no fallan", () => {
  expect(density([{ u: 1, v: 0.5 }, { u: -0.1, v: 0.5 }], 10, 1).some((v) => v > 0)).toBe(false);
  expect(density([{ u: 0, v: 0.999 }], 10, 1)[90]).toBeCloseTo(1);
});

test("el máximo se comparte entre niveles y tolera que no haya datos", () => {
  expect(peak([new Float32Array([0, 1]), new Float32Array([4])], 1)).toBe(4);
  expect(peak([new Float32Array(4)], 1)).toBe(1);
});

test("la escala de color va de transparente a casi blanco", () => {
  expect(heatColor(0)[3]).toBe(0);
  expect(heatColor(1)).toEqual([246, 214, 255, 245]);
  expect(heatColor(9)).toEqual(heatColor(1));
  expect(heatColor(0.3)[3]).toBeGreaterThan(130);
});
