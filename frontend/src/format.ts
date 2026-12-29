import type { Match, Totals } from "./api";

const MAPS: Record<string, string> = {
  de_dust2: "Dust II",
  de_cbble: "Cobblestone",
  cs_italy: "Italy",
  cs_office: "Office",
};

const WEAPONS: Record<string, string> = {
  ak47: "AK-47",
  aug: "AUG",
  awp: "AWP",
  bizon: "PP-Bizon",
  c4: "Bomba C4",
  cz75a: "CZ75-Auto",
  deagle: "Desert Eagle",
  decoy: "Señuelo",
  elite: "Dual Berettas",
  famas: "FAMAS",
  fiveseven: "Five-SeveN",
  flashbang: "Flash",
  g3sg1: "G3SG1",
  galilar: "Galil AR",
  glock: "Glock-18",
  hegrenade: "Granada HE",
  hkp2000: "P2000",
  incgrenade: "Incendiaria",
  incendiary: "Incendiaria",
  inferno: "Fuego",
  knife: "Cuchillo",
  m249: "M249",
  m4a1: "M4A4",
  m4a1_silencer: "M4A1-S",
  mac10: "MAC-10",
  mag7: "MAG-7",
  molotov: "Molotov",
  mp5sd: "MP5-SD",
  mp7: "MP7",
  mp9: "MP9",
  negev: "Negev",
  nova: "Nova",
  p250: "P250",
  planted_c4: "Bomba",
  p90: "P90",
  revolver: "R8 Revolver",
  sawedoff: "Recortada",
  scar20: "SCAR-20",
  sg556: "SG 553",
  smokegrenade: "Humo",
  ssg08: "SSG 08",
  taser: "Zeus x27",
  tec9: "Tec-9",
  ump45: "UMP-45",
  usp_silencer: "USP-S",
  xm1014: "XM1014",
};

export function mapName(id: string): string {
  if (MAPS[id]) return MAPS[id];
  const words = id.replace(/^(de|cs|ar)_/, "").split("_");
  return words.map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");
}

export function weaponName(id: string): string {
  return WEAPONS[id] ?? (/knife|bayonet/.test(id) ? "Cuchillo" : id);
}

const decimal = new Intl.NumberFormat("es-ES", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
export const oneDecimal = (value: number) => decimal.format(value);
const hundredths = new Intl.NumberFormat("es-ES", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const ratio = (value: number) => hundredths.format(value);
export const percent = (value: number | null) => (value === null ? "–" : `${Math.round(value)} %`);

const date = new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "short", year: "numeric" });
const time = new Intl.DateTimeFormat("es-ES", { hour: "2-digit", minute: "2-digit" });
export const shortDate = (iso: string) => date.format(new Date(iso));
export const shortTime = (iso: string) => time.format(new Date(iso));

/** Valor para <input type="datetime-local">, en hora local. */
export function localInputValue(iso: string): string {
  const d = new Date(iso);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

/** Marcador con tu equipo primero, si participaste. */
export function score(match: Match): [number, number] {
  return match.player_team === "B" ? [match.score_b, match.score_a] : [match.score_a, match.score_b];
}

export const RESULT = { win: "Victoria", loss: "Derrota", draw: "Empate" } as const;

export function multikills(t: Totals): string {
  const parts = [t.k2 && `${t.k2}× 2K`, t.k3 && `${t.k3}× 3K`, t.k4 && `${t.k4}× 4K`, t.k5 && `${t.k5}× 5K`];
  return parts.filter(Boolean).join(", ") || "–";
}

const dollars = new Intl.NumberFormat("es-ES", { useGrouping: "always" });
export const money = (value: number) => `${dollars.format(value)} $`;

export function clock(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

const REASONS: Record<string, string> = {
  bomb_defused: "Bomba desactivada",
  target_bombed: "Explotó la bomba",
  target_saved: "Se acabó el tiempo",
  hostages_rescued: "Rehén rescatado",
  hostages_not_rescued: "Se acabó el tiempo",
  ct_win: "T eliminados",
  terrorists_win: "CT eliminados",
  terrorists_surrender: "Los T se rindieron",
  ct_surrender: "Los CT se rindieron",
};
/** Cómo acabó la ronda, o nada si la demo da un motivo que no conocemos. */
export const roundEnd = (reason: string | null) => (reason && REASONS[reason]) || "";

export const fraction = (part: number, total: number) => (total === 0 ? "–" : `${part} de ${total}`);
