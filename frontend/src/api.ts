export type Side = "CT" | "T";
export type Team = "A" | "B";

export interface Totals {
  rounds: number;
  rounds_won: number;
  kills: number;
  deaths: number;
  assists: number;
  headshots: number;
  damage: number;
  adr: number;
  kast: number;
  hs_pct: number | null;
  utility_damage: number;
  opening_kills: number;
  opening_deaths: number;
  trade_kills: number;
  traded_deaths: number;
  clutches: number;
  clutches_won: number;
  k2: number;
  k3: number;
  k4: number;
  k5: number;
}

export interface Match {
  id: number;
  file_name: string;
  map_name: string;
  played_at: string;
  played_at_source: "match_id" | "file" | "manual";
  score_a: number;
  score_b: number;
  player_team: Team | null;
  result: "win" | "loss" | "draw" | null;
  outdated: boolean;
}

export type MatchRow = Match & { stats: Totals | null };

export interface MatchPlayer extends Totals {
  player_id: string;
  name: string;
  team: Team;
  sides: Partial<Record<Side, Totals>>;
}

export type MatchDetail = Match & { players: MatchPlayer[] };

export interface Job {
  id: number;
  path: string;
  file_name: string;
  status: "queued" | "running" | "done" | "duplicate" | "failed" | "cancelled";
  stage: string | null;
  progress: number;
  error: string | null;
  match_id: number | null;
}

export interface Player {
  player_id: string;
  name: string;
  matches: number;
}

export interface Tally {
  won: number;
  lost: number;
  total: number;
}

export interface Duel {
  round: number;
  tick: number;
  won: boolean;
  weapon: string;
  headshot: boolean;
  distance_m: number | null;
  rival_id: string;
  side: Side;
}

export interface Duels {
  rivals: (Tally & { rival_id: string; name: string | null })[];
  weapons: (Tally & { weapon: string })[];
  distances: (Tally & { band: string | null })[];
  duels: Duel[];
}

export interface UtilityTotals {
  flash_thrown: number;
  he_thrown: number;
  smoke_thrown: number;
  molotov_thrown: number;
  decoy_thrown: number;
  he_damage: number;
  fire_damage: number;
  effective_flashes: number;
  enemies_flashed: number;
  enemy_blind_s: number;
  mates_flashed: number;
  mate_blind_s: number;
  self_flashed: number;
  self_blind_s: number;
}

export type PlayerUtility = UtilityTotals & { player_id: string; sides: Partial<Record<Side, UtilityTotals>> };

export type Level = "upper" | "lower";

export interface MapEvent {
  kind: "kill" | "death";
  round: number;
  tick: number;
  second: number;
  side: Side;
  weapon: string;
  headshot: boolean;
  u: number;
  v: number;
  level: Level;
  rival: string | null;
  rival_u: number | null;
  rival_v: number | null;
  rival_level: Level | null;
  distance_m: number | null;
}

/** Una lista por columna; la posición i de todas describe el mismo punto. */
export interface MapPositions {
  round: number[];
  side: Side[];
  weapon: (string | null)[];
  u: number[];
  v: number[];
  level: Level[];
}

export interface Heatmap {
  radar: { map_name: string; levels: Level[] } | null;
  events: MapEvent[];
  positions: MapPositions;
  positions_per_second: number;
}

export interface RoundPlayer {
  player_id: string;
  side: Side;
  team: Team;
  equipment_value: number | null;
  money: number | null;
}

export interface RoundKill {
  tick: number;
  second: number;
  attacker_id: string | null;
  attacker_side: Side | null;
  victim_id: string;
  victim_side: Side;
  assister_id: string | null;
  assist_flash: boolean;
  weapon: string;
  headshot: boolean;
}

export interface RoundBomb {
  second: number;
  event: string;
  player_id: string | null;
  site: string | null;
}

export interface Round {
  round: number;
  winner: Side;
  winner_team: Team;
  ct_team: Team;
  reason: string | null;
  players: RoundPlayer[];
  kills: RoundKill[];
  bomb: RoundBomb[];
}

/** Una muestra por cada valor de `times`; null si está muerto o desconectado. */
export interface Track {
  player_id: string;
  name: string;
  side: Side;
  u: (number | null)[];
  v: (number | null)[];
  level: (Level | null)[];
  yaw: (number | null)[];
  health: (number | null)[];
  weapon: (string | null)[];
  has_bomb: (boolean | null)[];
}

export type GrenadeType = "flash" | "he" | "smoke" | "molotov" | "decoy";

export interface Flight {
  type: GrenadeType;
  side: Side | null;
  time: number[];
  u: number[];
  v: number[];
  level: Level[];
}

export interface Effect {
  type: Exclude<GrenadeType, "decoy">;
  side: Side | null;
  u: number;
  v: number;
  level: Level;
  start: number;
  end: number;
  radius: number;
}

/** Bomba o rehenes. */
export interface BombEvent {
  event: string;
  player_id: string | null;
  site: string | null;
  u: number;
  v: number;
  level: Level;
  time: number;
}

/** Los tiempos son segundos desde que acaba la compra. */
export interface Replay {
  radar: { map_name: string; levels: Level[] };
  end: number;
  close: number;
  times: number[];
  players: Track[];
  grenades: Flight[];
  effects: Effect[];
  bomb: BombEvent[];
  blinds: { player_id: string; start: number; duration: number }[];
}

/** Un punto de mejora. `rate` y `mates_rate` son porcentajes de fallos sobre las ocasiones. */
export interface AdvicePoint {
  rule: string;
  detail: string | null;
  cases: number;
  chances: number;
  rate: number;
  mates_rate: number;
  clear: boolean;
  small: boolean;
  matches: number;
  matches_worse: number;
}

/** Mediana en ms. `level` es null si hay pocas muestras. */
export interface Reaction {
  ms: number;
  samples: number;
  level: "normal" | "low" | null;
}

export interface Signal {
  rule: string;
  value: number;
  samples: number;
  enough: boolean;
  points: number;
}

export interface Moment {
  rule: string;
  round: number;
  tick: number;
  second: number;
  rival: string | null;
  value: number | null;
}

/** `score` es un índice de 0 a 100, no una probabilidad; null si no hay muestra. */
export interface PlayerSuspicion {
  player_id: string;
  score: number | null;
  confidence: "low" | "medium" | null;
  encounters: number;
  reaction: Reaction | null;
  signals: Signal[];
  moments: Moment[];
}

export interface SuspicionReport {
  /** Si está descargada la geometría del mapa. */
  geometry: boolean;
  players: PlayerSuspicion[];
}

export type Group = Totals & { matches: number; wins: number; losses: number };

export interface Progress {
  maps: (Group & { map_name: string })[];
  periods: { recent: Group; before: Group } | null;
}

export interface ImportResult {
  accepted: Job[];
  rejected: { path: string; reason: string }[];
}

const token = readToken();

/** El token llega en la dirección al abrir la ventana. Se guarda para sobrevivir a una recarga. */
function readToken(): string {
  const url = new URL(location.href);
  const received = url.searchParams.get("token");
  if (received) {
    sessionStorage.setItem("token", received);
    url.searchParams.delete("token");
    history.replaceState(null, "", url);
  }
  return received ?? sessionStorage.getItem("token") ?? "";
}

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: { "X-Token": token, ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("La aplicación no responde. Ciérrala y vuelve a abrirla.");
  }
  if (!response.ok) {
    const detail = await response.json().then((d) => d.detail, () => null);
    throw new Error(typeof detail === "string" ? detail : `Error ${response.status} al hablar con la aplicación.`);
  }
  return response;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await send(method, path, body);
  return response.status === 204 ? (undefined as T) : response.json();
}

const radars = new Map<string, Promise<string>>();

/** Imagen del radar como URL local: una etiqueta <img> no puede enviar el token. */
export function radarImage(map: string, level: Level): Promise<string> {
  const path = `/maps/${map}/${level}.png`;
  let image = radars.get(path);
  if (!image) {
    image = send("GET", path).then(async (response) => URL.createObjectURL(await response.blob()));
    image.catch(() => radars.delete(path));
    radars.set(path, image);
  }
  return image;
}

const onlyMap = (map: string) => (map ? `?map=${encodeURIComponent(map)}` : "");

export const api = {
  matches: () => request<MatchRow[]>("GET", "/matches"),
  match: (id: number) => request<MatchDetail>("GET", `/matches/${id}`),
  duels: (id: number, player: string) =>
    request<Duels>("GET", `/matches/${id}/duels?player=${encodeURIComponent(player)}`),
  utility: (id: number) => request<PlayerUtility[]>("GET", `/matches/${id}/utility`),
  heatmap: (id: number, player: string) =>
    request<Heatmap>("GET", `/matches/${id}/heatmap?player=${encodeURIComponent(player)}`),
  rounds: (id: number) => request<Round[]>("GET", `/matches/${id}/rounds`),
  replay: (id: number, round: number) =>
    request<Replay | { radar: null }>("GET", `/matches/${id}/rounds/${round}/replay`),
  advice: (id: number, player: string) =>
    request<(AdvicePoint & { rounds: number[] })[]>("GET", `/matches/${id}/advice?player=${encodeURIComponent(player)}`),
  suspicion: (id: number) => request<SuspicionReport>("GET", `/matches/${id}/suspicion`),
  progress: (map: string) => request<Progress>("GET", `/progress${onlyMap(map)}`),
  repeatedAdvice: (map: string) =>
    request<{ matches: number; points: AdvicePoint[] }>("GET", `/progress/advice${onlyMap(map)}`),
  downloadMap: (map: string) => request<unknown>("POST", `/maps/${map}/download`),
  downloadGeometry: (map: string) => request<void>("POST", `/maps/${map}/geometry`),
  setDate: (id: number, date: Date) => request<Match>("PATCH", `/matches/${id}`, { played_at: date.toISOString() }),
  deleteMatch: (id: number) => request<void>("DELETE", `/matches/${id}`),
  players: () => request<Player[]>("GET", "/players"),
  me: () => request<{ player_id: string | null }>("GET", "/me"),
  setMe: (player_id: string) => request<unknown>("PUT", "/me", { player_id }),
  jobs: () => request<Job[]>("GET", "/imports"),
  addImports: (paths: string[]) => request<ImportResult>("POST", "/imports", { paths }),
  cancelImport: (id: number) => request<Job>("POST", `/imports/${id}/cancel`),
  clearImports: () => request<void>("DELETE", "/imports"),
};
