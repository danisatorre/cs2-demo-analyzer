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

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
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
  return response.status === 204 ? (undefined as T) : response.json();
}

export const api = {
  matches: () => request<MatchRow[]>("GET", "/matches"),
  match: (id: number) => request<MatchDetail>("GET", `/matches/${id}`),
  duels: (id: number, player: string) =>
    request<Duels>("GET", `/matches/${id}/duels?player=${encodeURIComponent(player)}`),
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
