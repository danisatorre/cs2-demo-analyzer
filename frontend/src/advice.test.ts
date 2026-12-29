import { expect, test } from "vitest";
import source from "../../src/cs2da/metrics/advice.py?raw";
import { describe } from "./advice";
import type { AdvicePoint } from "./api";

const point = (rule: string, detail: string | null = null): AdvicePoint => ({
  rule, detail, cases: 8, chances: 14, rate: 57, mates_rate: 29, clear: true, small: false, matches: 1, matches_worse: 1,
});

test("cada consejo dice los casos y las ocasiones", () => {
  expect(describe(point("no_damage")).fact).toBe("8 de 14 rondas sin dañar a ningún rival");
  expect(describe(point("distance", "10-20 m")).title).toBe("Duelos a 10–20 m");
  expect(describe(point("distance", "30+ m")).title).toBe("Duelos a 30 m o más");
});

test("todas las reglas del análisis tienen texto", () => {
  const rules = [...source.slice(source.indexOf("RULES:")).matchAll(/^ {4}"(\w+)":/gm)].map((m) => m[1]!);
  expect(rules.length).toBeGreaterThan(10);
  for (const rule of rules) expect(describe(point(rule, "0-10 m")).tip, rule).not.toBe("");
});
