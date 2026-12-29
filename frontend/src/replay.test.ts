import { expect, test } from "vitest";
import type { BombEvent, Flight, Track } from "./api";
import { bombAt, carriesHostage, flightAt, indexAt, lastPlace, mixAngle, poseAt } from "./replay";

const track = (u: (number | null)[]): Track => ({
  player_id: "a",
  name: "a",
  side: "T",
  u,
  v: u.map((x) => (x === null ? null : 0.5)),
  level: u.map((x) => (x === null ? null : "upper")),
  yaw: u.map((x) => (x === null ? null : 0)),
  health: u.map(() => 100),
  weapon: u.map(() => null),
  has_bomb: u.map(() => false),
});

test("la muestra vigente es la última que ya ha pasado", () => {
  expect([-1, 0, 0.9, 1, 5].map((t) => indexAt([0, 1, 2], t))).toEqual([-1, 0, 0, 1, 2]);
  expect(indexAt([], 1)).toBe(-1);
});

test("el giro toma el camino corto", () => {
  expect(mixAngle(350, 10, 0.5)).toBe(360);
  expect(mixAngle(10, -10, 0.5)).toBe(0);
});

test("la posición se interpola salvo en saltos y al final", () => {
  expect(poseAt(track([0.1, 0.12]), [0, 1], 0.5)?.u).toBeCloseTo(0.11);
  expect(poseAt(track([0.1, 0.9]), [0, 1], 0.5)?.u).toBe(0.1);
  expect(poseAt(track([0.1, 0.12]), [0, 1], 99)?.u).toBe(0.12);
  expect(poseAt(track([0.1, 0.12]), [0.2, 1], 0)?.u).toBe(0.1);
});

test("un muerto no tiene posición, pero sí el último sitio donde estuvo", () => {
  const dead = track([0.1, 0.12, null, null]);
  expect(poseAt(dead, [0, 1, 2, 3], 1.5)?.u).toBe(0.12);
  expect(poseAt(dead, [0, 1, 2, 3], 3)).toBeNull();
  expect(lastPlace(dead, [0, 1, 2, 3], 3)?.u).toBe(0.12);
  expect(lastPlace(track([null]), [0], 3)).toBeNull();
});

test("la granada solo existe mientras vuela", () => {
  const flight: Flight = { type: "he", side: "T", time: [1, 2], u: [0, 1], v: [0, 0], level: ["upper", "upper"] };
  expect(flightAt(flight, 0.9)).toBeNull();
  expect(flightAt(flight, 1.5)?.place.u).toBe(0.5);
  expect(flightAt(flight, 2)?.trail).toHaveLength(3);
  expect(flightAt(flight, 2.1)).toBeNull();
});

test("la bomba pasa de mano, cae, se planta y se desactiva", () => {
  const event = (time: number, name: string): BombEvent => ({
    player_id: null,
    time, event: name, site: null, u: time, v: 0, level: "upper",
  });
  const events = [
    event(1, "drop"), event(2, "pickup"), event(3, "start_plant"), event(4, "finish_plant"),
    event(5, "drop"), event(6, "defuse"), event(7, "pickup"),
  ];
  expect([0, 1, 2, 3, 4, 5, 6, 7].map((t) => bombAt(events, t).status)).toEqual([
    "carried", "dropped", "carried", "carried", "planted", "planted", "defused", "defused",
  ]);
  const defused = bombAt(events, 9);
  expect(defused.status === "defused" && defused.place.u).toBe(4);
});

test("un jugador lleva al rehén hasta que lo suelta o lo rescata", () => {
  const event = (time: number, name: string, player_id: string): BombEvent => ({
    event: name, player_id, site: null, u: 0, v: 0, level: "upper", time,
  });
  const events = [event(1, "hostage_pickup", "a"), event(2, "pickup", "a"), event(3, "hostage_rescue", "a")];
  expect([0, 1, 2.5, 3].map((t) => carriesHostage(events, "a", t))).toEqual([false, true, true, false]);
  expect(carriesHostage(events, "b", 2)).toBe(false);
});
