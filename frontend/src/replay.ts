import type { BombEvent, Flight, Level, Track } from "./api";

export interface Place {
  u: number;
  v: number;
  level: Level;
}

/** Índice de la última muestra que no es posterior a `time`, o -1 si aún no hay ninguna. */
export function indexAt(times: number[], time: number): number {
  let low = 0;
  let high = times.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (times[middle]! <= time) low = middle + 1;
    else high = middle;
  }
  return low - 1;
}

const mix = (a: number, b: number, t: number) => a + (b - a) * t;

/** Gira por el camino corto: de 350° a 10° pasa por 0°. */
export function mixAngle(a: number, b: number, t: number): number {
  const turn = ((((b - a) % 360) + 540) % 360) - 180;
  return a + turn * t;
}

/** Más de esto entre dos muestras (1/8 de segundo) no es moverse, sino aparecer en otro sitio. */
const JUMP = 0.03;

export interface Pose extends Place {
  yaw: number;
}

/** Posición entre muestras, o null si está muerto o desconectado. */
export function poseAt(track: Track, times: number[], time: number): Pose | null {
  const i = Math.max(0, indexAt(times, time));
  const u = track.u[i];
  const v = track.v[i];
  if (u == null || v == null) return null;
  const pose = { u, v, level: track.level[i]!, yaw: track.yaw[i]! };
  const nextU = track.u[i + 1];
  const nextV = track.v[i + 1];
  if (nextU == null || nextV == null || Math.hypot(nextU - u, nextV - v) > JUMP) return pose;
  const t = Math.min(1, Math.max(0, (time - times[i]!) / (times[i + 1]! - times[i]!)));
  return { ...pose, u: mix(u, nextU, t), v: mix(v, nextV, t), yaw: mixAngle(pose.yaw, track.yaw[i + 1]!, t) };
}

/** Último sitio en el que se vio con vida al jugador antes de `time`. */
export function lastPlace(track: Track, times: number[], time: number): Place | null {
  for (let i = indexAt(times, time); i >= 0; i--) {
    if (track.u[i] != null) return { u: track.u[i]!, v: track.v[i]!, level: track.level[i]! };
  }
  return null;
}

/** Granada en el aire y su estela, o null si no está volando. */
export function flightAt(flight: Flight, time: number): { place: Place; trail: Place[] } | null {
  const last = flight.time.length - 1;
  if (time < flight.time[0]! || time > flight.time[last]!) return null;
  const i = indexAt(flight.time, time);
  const point = (n: number): Place => ({ u: flight.u[n]!, v: flight.v[n]!, level: flight.level[n]! });
  const here = point(i);
  if (i < last) {
    const t = (time - flight.time[i]!) / (flight.time[i + 1]! - flight.time[i]!);
    here.u = mix(here.u, flight.u[i + 1]!, t);
    here.v = mix(here.v, flight.v[i + 1]!, t);
  }
  return { place: here, trail: [...Array.from({ length: i + 1 }, (_, n) => point(n)), here] };
}

export type BombState = { status: "carried" } | { status: "dropped" | "planted" | "defused"; place: BombEvent };

/** Estado de la bomba. Mientras alguien la lleva, su posición es la del jugador. */
export function bombAt(events: BombEvent[], time: number): BombState {
  let state: BombState = { status: "carried" };
  for (const event of events) {
    if (event.time > time) break;
    if (event.event === "finish_plant") state = { status: "planted", place: event };
    else if (event.event === "defuse" && state.status === "planted") state = { status: "defused", place: state.place };
    else if (state.status === "planted" || state.status === "defused") continue;
    else if (event.event === "drop") state = { status: "dropped", place: event };
    else if (event.event === "pickup") state = { status: "carried" };
  }
  return state;
}

/** Si el jugador lleva un rehén. Al morir deja de llevarlo, pero eso ya lo dice su posición. */
export function carriesHostage(events: BombEvent[], player: string, time: number): boolean {
  const own = events.filter((e) => e.player_id === player && e.event.startsWith("hostage_") && e.time <= time);
  return own.at(-1)?.event === "hostage_pickup";
}
