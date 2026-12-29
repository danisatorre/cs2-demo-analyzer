import { describe, expect, it } from "vitest";
import { describeMoment, describeSignal, reactionLevel, scoreLevel } from "./suspicion";

describe("sospecha", () => {
  it("pinta de verde la reacción normal y de rojo la muy baja", () => {
    expect(reactionLevel({ ms: 450, samples: 20, level: "normal" })).toEqual({ tone: "good", word: "normal" });
    expect(reactionLevel({ ms: 150, samples: 20, level: "low" })).toEqual({ tone: "bad", word: "muy bajo" });
  });
  it("no colorea si faltan datos", () => {
    expect(reactionLevel({ ms: 150, samples: 2, level: null }).tone).toBe("unknown");
    expect(reactionLevel(null).word).toBe("sin datos");
  });
  it("traduce el índice a palabras", () => {
    expect([null, 0, 19, 20, 49, 50].map(scoreLevel)).toEqual([
      "Muestra insuficiente",
      "Dentro de lo normal",
      "Dentro de lo normal",
      "Conviene revisar",
      "Conviene revisar",
      "Muy inusual",
    ]);
  });
  it("describe señales y momentos", () => {
    const signal = { rule: "reaction", value: 328.1, samples: 9, enough: true, points: 0 };
    expect(describeSignal(signal).value).toBe("328 ms");
    const moment = { round: 1, tick: 1, second: 1, rival: "Ana", value: 1.25 };
    expect(describeMoment({ ...moment, rule: "tracking" })).toContain("Ana a través de una pared durante 1,3 s");
    expect(describeMoment({ ...moment, rule: "wall_kill", rival: null })).toContain("un rival");
  });
});
