import { useState } from "react";
import { api, type Duels as DuelsData, type MatchPlayer, type Tally } from "../api";
import { Notice } from "../components/Notice";
import { oneDecimal, percent, weaponName } from "../format";
import { useLoad } from "../hooks";

const MIN_SAMPLE = 5;
const BANDS = { "0-10 m": "0–10 m", "10-20 m": "10–20 m", "20-30 m": "20–30 m", "30+ m": "30 m o más" };

interface Props {
  matchId: number;
  player: MatchPlayer;
  players: MatchPlayer[];
}

export function Duels({ matchId, player, players }: Props) {
  const { data, error } = useLoad(() => api.duels(matchId, player.player_id), [matchId, player.player_id]);
  if (error) return <Notice tone="bad">{error}</Notice>;
  if (!data) return null;
  if (data.duels.length === 0) return <p>{player.name} no tuvo ningún duelo con kill en esta partida.</p>;

  const won = data.duels.filter((d) => d.won).length;
  const lost = data.duels.length - won;
  const bands = Object.entries(BANDS).map(([band, label]) => ({
    label,
    ...(data.distances.find((d) => d.band === band) ?? none),
  }));
  return (
    <>
      <p className="lead">
        {player.name} ganó <strong>{won}</strong> duelos y perdió <strong>{lost}</strong>. Un duelo es una kill entre los
        dos: los intercambios sin baja no cuentan.
      </p>
      <div className="legend">
        <span>
          <i className="key lost" /> Perdidos
        </span>
        <span>
          <i className="key won" /> Ganados
        </span>
        <span className="muted">El porcentaje aparece a partir de {MIN_SAMPLE} duelos.</span>
      </div>
      <div className="duel-grid">
        <section>
          <h2>Por rival</h2>
          <Butterfly rows={data.rivals.map((r) => ({ label: r.name ?? "Desconocido", ...r }))} />
        </section>
        <section>
          <h2>Por distancia</h2>
          <Butterfly rows={bands} />
        </section>
        <section>
          <h2>Armas con las que ganó</h2>
          <WeaponBars data={data} side="won" />
        </section>
        <section>
          <h2>Armas con las que perdió</h2>
          <WeaponBars data={data} side="lost" />
        </section>
      </div>
      <DuelList data={data} players={players} />
    </>
  );
}

const none: Tally = { won: 0, lost: 0, total: 0 };

/** Perdidos hacia la izquierda y ganados hacia la derecha, con la misma escala. */
function Butterfly({ rows }: { rows: ({ label: string } & Tally)[] }) {
  const max = Math.max(1, ...rows.flatMap((r) => [r.won, r.lost]));
  return (
    <ul className="butterfly">
      {rows.map((r) => (
        <li key={r.label} title={`${r.label}: ${r.won} ganados, ${r.lost} perdidos`}>
          <span className="label">{r.label}</span>
          <span className="half left">
            <span className="num">{r.lost}</span>
            <i style={{ width: `${(r.lost / max) * 100}%` }} />
          </span>
          <span className="half right">
            <i style={{ width: `${(r.won / max) * 100}%` }} />
            <span className="num">{r.won}</span>
          </span>
          <span className="num muted">{r.total >= MIN_SAMPLE ? percent((r.won / r.total) * 100) : ""}</span>
        </li>
      ))}
    </ul>
  );
}

function WeaponBars({ data, side }: { data: DuelsData; side: "won" | "lost" }) {
  // Se agrupa por nombre visible: hay un identificador por cada modelo de cuchillo.
  const counts = new Map<string, number>();
  for (const w of data.weapons) {
    if (w[side] > 0) counts.set(weaponName(w.weapon), (counts.get(weaponName(w.weapon)) ?? 0) + w[side]);
  }
  const rows = [...counts].sort((a, b) => b[1] - a[1]);
  // Misma escala en las dos listas, para poder compararlas.
  const max = Math.max(...data.weapons.flatMap((w) => [w.won, w.lost]));
  if (rows.length === 0) return <p className="muted">Ninguna.</p>;
  return (
    <ul className="bars">
      {rows.map(([name, count]) => (
        <li key={name}>
          <span className="label">{name}</span>
          <span className={`track ${side}`}>
            <i style={{ width: `${(count / max) * 100}%` }} />
            <span className="num">{count}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

function DuelList({ data, players }: { data: DuelsData; players: MatchPlayer[] }) {
  const [rival, setRival] = useState("");
  const names = new Map(players.map((p) => [p.player_id, p.name]));
  // Al cambiar de jugador, el rival elegido puede no existir en la nueva lista.
  const active = data.rivals.some((r) => r.rival_id === rival) ? rival : "";
  const rows = data.duels.filter((d) => !active || d.rival_id === active);
  return (
    <section>
      <div className="section-head">
        <h2>Duelo a duelo</h2>
        <label>
          Rival
          <select value={active} onChange={(e) => setRival(e.target.value)}>
            <option value="">Todos</option>
            {data.rivals.map((r) => (
              <option key={r.rival_id} value={r.rival_id}>
                {r.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <table className="duel-list">
        <thead>
          <tr>
            <th className="num">Ronda</th>
            <th>Bando</th>
            <th>Resultado</th>
            <th>Rival</th>
            <th>Arma que mató</th>
            <th className="num">Distancia</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((d) => (
            <tr key={`${d.tick}-${d.rival_id}-${d.won}`}>
              <td className="num">{d.round}</td>
              <td>{d.side}</td>
              <td>
                <i className={`key ${d.won ? "won" : "lost"}`} /> {d.won ? "Ganado" : "Perdido"}
              </td>
              <td>{names.get(d.rival_id)}</td>
              <td>
                {weaponName(d.weapon)}
                {d.headshot && <span className="muted"> · headshot</span>}
              </td>
              <td className="num">{d.distance_m === null ? "–" : `${oneDecimal(d.distance_m)} m`}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
