import { useState } from "react";
import { api, type AdvicePoint, type Group, type MatchRow, type Totals } from "../api";
import { AdviceList } from "../components/AdviceList";
import { Notice } from "../components/Notice";
import { Trend } from "../components/Trend";
import { mapName, oneDecimal, percent, ratio } from "../format";
import { useLoad } from "../hooks";

/** Con menos partidas en un grupo se avisa. */
const FEW = 5;

const METRICS = {
  adr: { label: "ADR", value: (t: Totals) => t.adr, format: oneDecimal },
  kast: { label: "KAST", value: (t: Totals) => t.kast, format: percent },
  kd: { label: "K/D", value: (t: Totals) => (t.deaths ? t.kills / t.deaths : null), format: ratio },
  hs: { label: "Headshots", value: (t: Totals) => t.hs_pct, format: percent },
  opening: {
    label: "Primeras muertes",
    value: (t: Totals) => (t.opening_deaths / t.rounds) * 100,
    format: percent,
  },
};
type Metric = keyof typeof METRICS;
const KEYS = Object.keys(METRICS) as Metric[];

const show = (metric: Metric, totals: Totals) => {
  const value = METRICS[metric].value(totals);
  return value === null ? "–" : METRICS[metric].format(value);
};

export function ProgressPage({ matches, me }: { matches: MatchRow[]; me: string | null }) {
  const [map, setMap] = useState("");
  const [metric, setMetric] = useState<Metric>("adr");
  const { data, error } = useLoad(() => api.progress(map), [map, me, matches]);

  const mine = matches.filter((m) => m.stats);
  if (mine.length === 0) {
    return (
      <section className="empty">
        <h1>Evolución</h1>
        <p>Importa partidas tuyas y elige quién eres para ver cómo cambian tus números.</p>
        <a href="#/">Ir a partidas</a>
      </section>
    );
  }
  const maps = [...new Set(mine.map((m) => m.map_name))].sort((a, b) => mapName(a).localeCompare(mapName(b)));
  const shown = mine.filter((m) => !map || m.map_name === map).reverse();
  const { label, value, format } = METRICS[metric];
  const all = data?.maps.filter((m) => !map || m.map_name === map) ?? [];

  return (
    <>
      <div className="page-head">
        <h1>Evolución</h1>
        <label>
          Mapa
          <select value={map} onChange={(e) => setMap(e.target.value)}>
            <option value="">Todos</option>
            {maps.map((m) => (
              <option key={m} value={m}>
                {mapName(m)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {error && <Notice tone="bad">{error}</Notice>}

      <section className="block">
        <div className="section-head">
          <h2>Partida a partida</h2>
          <div className="segments" role="group" aria-label="Dato">
            {KEYS.map((key) => (
              <button key={key} aria-pressed={key === metric} onClick={() => setMetric(key)}>
                {METRICS[key].label}
              </button>
            ))}
          </div>
        </div>
        <Trend
          matches={shown}
          value={(m) => value(m.stats!)}
          format={format}
          label={label}
          average={all.length ? value(sum(all)) : null}
        />
        <p className="legend muted">
          <span>
            <i className="dot win" /> Victoria
          </span>
          <span>
            <i className="dot loss" /> Derrota
          </span>
          {shown.length > 1 && all.length > 0 && <span>Línea discontinua: conjunto, {show(metric, sum(all))}</span>}
          {metric === "opening" && <span>Porcentaje de rondas; cuanto menos, mejor</span>}
          <span>Pulsa un punto para abrir la partida</span>
        </p>
      </section>

      {data && (
        <div className="summary compare">
          <section>
            <h2>Por mapa</h2>
            <Groups rows={data.maps.map((m) => [mapName(m.map_name), m])} first="Mapa" />
          </section>
          <section>
            <h2>Últimas partidas y anteriores</h2>
            {data.periods ? (
              <Groups
                rows={[
                  [`Últimas ${data.periods.recent.matches}`, data.periods.recent],
                  ["Anteriores", data.periods.before],
                ]}
                first="Periodo"
              />
            ) : (
              <p className="muted">Hacen falta al menos 4 partidas{map && " en este mapa"} para comparar.</p>
            )}
          </section>
        </div>
      )}
      <Repeated map={map} me={me} matches={matches} />
    </>
  );
}

/** Suma lo que necesitan las métricas para sacar el conjunto de varios mapas. */
function sum(groups: Group[]): Totals {
  const add = (key: keyof Totals) => groups.reduce((total, g) => total + (g[key] ?? 0), 0);
  const [rounds, kills, damage, headshots] = [add("rounds"), add("kills"), add("damage"), add("headshots")];
  return {
    ...groups[0]!,
    rounds,
    kills,
    damage,
    headshots,
    deaths: add("deaths"),
    opening_deaths: add("opening_deaths"),
    adr: damage / rounds,
    kast: groups.reduce((total, g) => total + g.kast * g.rounds, 0) / rounds,
    hs_pct: kills ? (headshots / kills) * 100 : null,
  };
}

function Groups({ rows, first }: { rows: [string, Group][]; first: string }) {
  return (
    <>
      <div className="scroll">
        <table className="groups">
          <thead>
            <tr>
              <th>{first}</th>
              <th className="num">Partidas</th>
              <th className="num">Ganadas</th>
              {KEYS.map((key) => (
                <th key={key} className="num">
                  {METRICS[key].label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([name, group]) => (
              <tr key={name}>
                <th scope="row">{name}</th>
                <td className="num">
                  {group.matches}
                  {group.matches < FEW && <span aria-label=", muestra pequeña"> *</span>}
                </td>
                <td className="num">{group.wins}</td>
                {KEYS.map((key) => (
                  <td key={key} className="num">
                    {show(key, group)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.some(([, group]) => group.matches < FEW) && (
        <p className="muted">* Menos de {FEW} partidas: muestra pequeña, las diferencias pueden ser casualidad.</p>
      )}
    </>
  );
}

function Repeated({ map, me, matches }: { map: string; me: string | null; matches: MatchRow[] }) {
  const { data, error } = useLoad(() => api.repeatedAdvice(map).then((found) => ({ ...found, map })), [map, me, matches]);
  if (error) return <Notice tone="bad">{error}</Notice>;
  if (data?.map !== map) return <p className="muted">Buscando lo que se repite…</p>;
  if (data.matches < 2) return <p className="muted">Con una sola partida no se puede ver qué se repite.</p>;
  const points = data.points.filter((p) => p.clear);
  return (
    <section className="block">
      <h2>Lo que se repite</h2>
      <p className="lead muted">
        Sumando {map ? `las últimas ${data.matches} partidas en ${mapName(map)}` : `las últimas ${data.matches} partidas`}, en qué
        fallas más que tus compañeros.
        {data.matches < FEW && " Son pocas partidas: tómalo como una pista."}
      </p>
      {points.length === 0 ? (
        <p>No hay nada que se repita con claridad.</p>
      ) : (
        <AdviceList
          points={points}
          who="Tú"
          evidence={(p: AdvicePoint) => (
            <span className="muted">
              Peor que tus compañeros en {p.matches_worse} de {p.matches} partidas
            </span>
          )}
        />
      )}
    </section>
  );
}
