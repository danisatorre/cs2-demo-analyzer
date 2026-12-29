import { useMemo, useState } from "react";
import { api, type Heatmap, type Level, type MapEvent, type MatchDetail, type MatchPlayer, type Side } from "../api";
import { Notice } from "../components/Notice";
import { RadarFrame } from "../components/RadarFrame";
import { density, peak } from "../density";
import { mapName, oneDecimal, weaponName } from "../format";
import { useLoad } from "../hooks";

type Layer = "positions" | "kill" | "death" | "both";

const LAYERS: [Layer, string][] = [
  ["positions", "Posiciones"],
  ["kill", "Kills"],
  ["death", "Muertes"],
  ["both", "Kills y muertes"],
];
const LEVEL_NAMES = { upper: "Nivel superior", lower: "Nivel inferior" };
const GRID = 256;

export function MapView({ match, player }: { match: MatchDetail; player: MatchPlayer }) {
  const { data, error, reload } = useLoad(() => api.heatmap(match.id, player.player_id), [match.id, player.player_id]);
  if (error) return <Notice tone="bad">{error}</Notice>;
  if (!data) return null;
  if (!data.radar) return <DownloadRadars map={match.map_name} onDone={reload} />;
  return <Explorer data={data} radar={data.radar} match={match} player={player} />;
}

function DownloadRadars({ map, onDone }: { map: string; onDone: () => void }) {
  const [state, setState] = useState<"idle" | "working">("idle");
  const [error, setError] = useState<string | null>(null);
  const start = () => {
    setState("working");
    setError(null);
    api
      .downloadMap(map)
      .then(onDone, (reason: Error) => setError(reason.message))
      .finally(() => setState("idle"));
  };
  return (
    <section className="empty">
      <h2>Falta el radar de {mapName(map)}</h2>
      <p>
        Se descargan los radares de todos los mapas, unos 3 MB, desde el proyecto awpy-data en GitHub. Después el mapa
        funciona sin conexión.
      </p>
      {error && <Notice tone="bad">{error}</Notice>}
      <button className="primary" onClick={start} disabled={state === "working"}>
        {state === "working" ? "Descargando…" : "Descargar radares"}
      </button>
    </section>
  );
}

interface ExplorerProps {
  data: Heatmap;
  radar: NonNullable<Heatmap["radar"]>;
  match: MatchDetail;
  player: MatchPlayer;
}

const key = (e: MapEvent) => `${e.kind}-${e.tick}-${e.rival ?? ""}`;

function Explorer({ data, radar, match, player }: ExplorerProps) {
  const [layer, setLayer] = useState<Layer>("positions");
  const [side, setSide] = useState<Side | "">("");
  const [weapon, setWeapon] = useState("");
  const [round, setRound] = useState(0);
  const [focus, setFocus] = useState<string | null>(null);
  const { positions, events } = data;

  // Las opciones de arma dependen de la capa: la que se llevaba en la mano o la que mató.
  const weapons = useMemo(() => {
    const used = layer === "positions" ? positions.weapon : events.filter((e) => inLayer(e, layer)).map((e) => e.weapon);
    return [...new Set(used.filter((w) => w !== null).map(weaponName))].sort();
  }, [layer, positions, events]);
  const activeWeapon = weapons.includes(weapon) ? weapon : "";

  const { points, shown } = useMemo(() => {
    const fits = (s: Side, r: number, w: string | null) =>
      (!side || s === side) && (!round || r === round) && (!activeWeapon || (w !== null && weaponName(w) === activeWeapon));
    const shown = events.filter((e) => inLayer(e, layer) && fits(e.side, e.round, e.weapon));
    const points: Record<Level, { u: number; v: number }[]> = { upper: [], lower: [] };
    if (layer === "positions") {
      positions.u.forEach((u, i) => {
        if (fits(positions.side[i]!, positions.round[i]!, positions.weapon[i]!))
          points[positions.level[i]!].push({ u, v: positions.v[i]! });
      });
    } else for (const e of shown) points[e.level].push(e);
    return { points, shown };
  }, [events, positions, layer, side, round, activeWeapon]);

  const heat = useMemo(() => {
    if (layer === "both") return null;
    const sigma = layer === "positions" ? 2.5 : 8;
    const grids = radar.levels.map((level) => density(points[level], GRID, sigma));
    return { grids, peak: peak(grids, layer === "positions" ? 0.995 : 1) };
  }, [points, layer, radar]);

  const total = points.upper.length + points.lower.length;
  const rounds = match.score_a + match.score_b;
  return (
    <>
      <div className="filters">
        <div className="segments" role="group" aria-label="Qué se muestra">
          {LAYERS.map(([id, label]) => (
            <button key={id} aria-pressed={layer === id} onClick={() => setLayer(id)}>
              {label}
            </button>
          ))}
        </div>
        <label>
          Bando
          <select value={side} onChange={(e) => setSide(e.target.value as Side | "")}>
            <option value="">Los dos</option>
            <option>CT</option>
            <option>T</option>
          </select>
        </label>
        <label>
          {layer === "positions" ? "Arma en la mano" : "Arma que mató"}
          <select value={activeWeapon} onChange={(e) => setWeapon(e.target.value)}>
            <option value="">Todas</option>
            {weapons.map((w) => (
              <option key={w}>{w}</option>
            ))}
          </select>
        </label>
        <label>
          Ronda
          <select value={round} onChange={(e) => setRound(Number(e.target.value))}>
            <option value={0}>Todas</option>
            {Array.from({ length: rounds }, (_, i) => (
              <option key={i} value={i + 1}>
                {i + 1}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="map-layout">
        <div className={`radars ${radar.levels.length > 1 ? "two" : ""}`}>
          {radar.levels.map((level, i) => (
            <RadarFrame
              key={level}
              map={radar.map_name}
              level={level}
              caption={radar.levels.length > 1 ? LEVEL_NAMES[level] : undefined}
              heat={heat ? { grid: heat.grids[i]!, size: GRID, peak: heat.peak } : undefined}
            >
              {layer !== "positions" && <Marks events={shown} level={level} focus={focus} onFocus={setFocus} />}
            </RadarFrame>
          ))}
        </div>

        <aside>
          <Legend layer={layer} />
          {layer === "positions" ? (
            <p>
              {total === 0
                ? `${player.name} no tiene posiciones con estos filtros.`
                : `${duration(total / data.positions_per_second)} con vida, hasta que se decide cada ronda.`}
            </p>
          ) : shown.length === 0 ? (
            <p>No hay nada con estos filtros.</p>
          ) : (
            <ul className="events">
              {shown.map((e) => (
                <li key={key(e)}>
                  <button
                    data-focus={focus === key(e)}
                    onMouseEnter={() => setFocus(key(e))}
                    onMouseLeave={() => setFocus(null)}
                    onFocus={() => setFocus(key(e))}
                    onBlur={() => setFocus(null)}
                  >
                    <Shape kind={e.kind} />
                    <span>
                      {describe(e)}
                      <small>
                        Ronda {e.round} de {e.side}, {duration(e.second)} · {weaponText(e)}
                      </small>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>
      </div>
    </>
  );
}

const inLayer = (e: MapEvent, layer: Layer) => layer === "both" || e.kind === layer;

function describe(e: MapEvent): string {
  if (e.kind === "kill") return `Mató a ${e.rival ?? "un rival"}`;
  return e.rival ? `Murió ante ${e.rival}` : "Murió sin rival";
}

function weaponText(e: MapEvent): string {
  if (e.weapon === "world") return "caída, bomba o desconexión";
  const distance = e.distance_m === null ? "" : ` a ${oneDecimal(e.distance_m)} m`;
  return `${weaponName(e.weapon)}${distance}${e.headshot ? ", headshot" : ""}`;
}

function duration(seconds: number): string {
  const whole = Math.max(0, Math.round(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

function Shape({ kind }: { kind: MapEvent["kind"] }) {
  return (
    <svg className="shape" viewBox="-12 -12 24 24" aria-hidden="true">
      <Mark kind={kind} />
    </svg>
  );
}

/** Kill, círculo; muerte, aspa. La forma distingue sin depender del color. */
function Mark({ kind }: { kind: MapEvent["kind"] }) {
  if (kind === "kill") return <circle r={8} className="mark-kill" />;
  return (
    <g className="mark-death">
      <path d="M-7-7 7 7M7-7-7 7" className="halo" />
      <path d="M-7-7 7 7M7-7-7 7" />
    </g>
  );
}

interface MarksProps {
  events: MapEvent[];
  level: Level;
  focus: string | null;
  onFocus: (key: string | null) => void;
}

function Marks({ events, level, focus, onFocus }: MarksProps) {
  const here = events.filter((e) => e.level === level);
  const focused = events.find((e) => key(e) === focus);
  const last = here.find((e) => key(e) === focus);
  // La marca señalada se dibuja al final para que quede por encima.
  const ordered = last ? [...here.filter((e) => e !== last), last] : here;
  const rival = focused && focused.rival_u !== null && focused.rival_v !== null ? focused : null;
  return (
    <>
      {rival && rival.level === level && rival.rival_level === level && (
        <line
          className="sight"
          x1={rival.u * 1000}
          y1={rival.v * 1000}
          x2={rival.rival_u! * 1000}
          y2={rival.rival_v! * 1000}
        />
      )}
      {rival && rival.rival_level === level && (
        <g transform={`translate(${rival.rival_u! * 1000} ${rival.rival_v! * 1000})`}>
          <circle r={7} className="rival" />
          <text y={-14} textAnchor="middle">
            {rival.rival}
          </text>
        </g>
      )}
      {ordered.map((e) => (
        <g
          key={key(e)}
          transform={`translate(${e.u * 1000} ${e.v * 1000})`}
          opacity={focus && focus !== key(e) ? 0.35 : 1}
          onMouseEnter={() => onFocus(key(e))}
          onMouseLeave={() => onFocus(null)}
        >
          <circle r={18} fill="transparent" />
          <Mark kind={e.kind} />
        </g>
      ))}
    </>
  );
}

function Legend({ layer }: { layer: Layer }) {
  return (
    <div className="map-legend">
      {layer !== "both" && (
        <div>
          <i className="ramp" />
          <span className="ramp-ends muted">
            <span>{layer === "positions" ? "Menos tiempo" : "Menos"}</span>
            <span>{layer === "positions" ? "Más tiempo" : "Más"}</span>
          </span>
        </div>
      )}
      {(layer === "kill" || layer === "both") && (
        <p>
          <Shape kind="kill" /> Dónde estaba al matar
        </p>
      )}
      {(layer === "death" || layer === "both") && (
        <p>
          <Shape kind="death" /> Dónde murió
        </p>
      )}
      {layer !== "positions" && <p className="muted">Señala una marca para ver dónde estaba el rival.</p>}
    </div>
  );
}
