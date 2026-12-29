import { expect, test } from "vitest";
import type { Match, Totals } from "./api";
import { fraction, localInputValue, mapName, multikills, percent, score, weaponName } from "./format";

test("nombres de mapas y armas, también los desconocidos", () => {
  expect(mapName("de_dust2")).toBe("Dust II");
  expect(mapName("de_ancient_night")).toBe("Ancient Night");
  expect(weaponName("m4a1")).toBe("M4A4");
  expect(weaponName("knife_karambit")).toBe("Cuchillo");
  expect(weaponName("arma_nueva")).toBe("arma_nueva");
});

test("el marcador pone tu equipo primero", () => {
  const match = { score_a: 9, score_b: 13 } as Match;
  expect(score({ ...match, player_team: "B" })).toEqual([13, 9]);
  expect(score({ ...match, player_team: "A" })).toEqual([9, 13]);
  expect(score({ ...match, player_team: null })).toEqual([9, 13]);
});

test("sin datos se muestra un guion, no un cero", () => {
  expect(percent(null)).toBe("–");
  expect(percent(0)).toBe("0 %");
  expect(fraction(0, 0)).toBe("–");
  expect(fraction(0, 3)).toBe("0 de 3");
  expect(multikills({ k2: 0, k3: 0, k4: 0, k5: 0 } as Totals)).toBe("–");
  expect(multikills({ k2: 2, k3: 0, k4: 1, k5: 0 } as Totals)).toBe("2× 2K, 1× 4K");
});

test("la fecha editable conserva la hora local", () => {
  const iso = "2026-02-03T19:05:00+00:00";
  expect(new Date(localInputValue(iso)).getTime()).toBe(new Date(iso).getTime());
});

test("las armas en la mano también tienen nombre", () => {
  const held = ["c4", "flashbang", "incendiary", "smokegrenade", "knife_karambit", "bayonet", "desconocida"];
  expect(held.map(weaponName)).toEqual([
    "Bomba C4", "Flash", "Incendiaria", "Humo", "Cuchillo", "Cuchillo", "desconocida",
  ]);
});
