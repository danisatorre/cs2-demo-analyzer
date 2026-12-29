import { expect, test } from "vitest";
import { labelled, ticks } from "./trend";

test("las marcas del eje son redondas y cubren los datos", () => {
  expect(ticks([22.4, 73.8])).toEqual([20, 40, 60, 80]);
  expect(ticks([0.27, 1.1])).toEqual([0, 0.5, 1, 1.5]);
  expect(ticks([50, 50]).length).toBeGreaterThan(1);
  expect(ticks([0]).length).toBeGreaterThan(1);
});

test("las fechas que no caben se saltan, menos la última", () => {
  expect([...labelled(4, 10)]).toEqual([0, 1, 2, 3]);
  expect([...labelled(7, 3)]).toEqual([0, 3, 6]);
});
