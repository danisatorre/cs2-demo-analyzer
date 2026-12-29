import type { MatchDetail, MatchPlayer, Team, Totals } from "../api";
import { fraction, multikills, oneDecimal, percent } from "../format";

const ROWS: [label: string, help: string, value: (t: Totals) => string | number][] = [
  ["Kills / muertes / asistencias", "", (t) => `${t.kills} / ${t.deaths} / ${t.assists}`],
  ["ADR", "Daño a rivales por ronda jugada", (t) => oneDecimal(t.adr)],
  ["KAST", "Rondas con kill, asistencia, supervivencia o muerte vengada", (t) => percent(t.kast)],
  ["Headshots", "Porcentaje de sus kills", (t) => percent(t.hs_pct)],
  ["Primeras kills", "Rondas que abrió con una kill", (t) => t.opening_kills],
  ["Primeras muertes", "Rondas en las que fue la primera baja", (t) => t.opening_deaths],
  ["Trades hechos", "Kills a quien acababa de matar a un compañero, en 5 s o menos", (t) => t.trade_kills],
  ["Muertes vengadas", "Un compañero mató al autor en 5 s o menos", (t) => fraction(t.traded_deaths, t.deaths)],
  ["Clutches ganados", "Último vivo del equipo contra uno o más rivales", (t) => fraction(t.clutches_won, t.clutches)],
  ["Rondas con multikill", "2K son dos kills en una ronda; 3K, tres; y así hasta 5K", multikills],
  ["Rondas ganadas", "", (t) => fraction(t.rounds_won, t.rounds)],
];

interface Props {
  match: MatchDetail;
  player: MatchPlayer;
  teamNames: Record<Team, string>;
  onPick: (player: string) => void;
}

export function Summary({ match, player, teamNames, onPick }: Props) {
  const order: Team[] = match.player_team === "B" ? ["B", "A"] : ["A", "B"];
  const { CT, T } = player.sides;
  return (
    <div className="summary">
      <section>
        <h2>{player.name}</h2>
        <table className="by-side">
          <thead>
            <tr>
              <th />
              <th className="num">Total</th>
              <th className="num">
                <i className="key ct" /> CT
              </th>
              <th className="num">
                <i className="key t" /> T
              </th>
            </tr>
          </thead>
          <tbody>
            {ROWS.map(([label, help, value]) => (
              <tr key={label}>
                <th scope="row">
                  {label}
                  {help && <small>{help}</small>}
                </th>
                <td className="num total">{value(player)}</td>
                <td className="num">{CT ? value(CT) : "–"}</td>
                <td className="num">{T ? value(T) : "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section>
        <h2>Marcador</h2>
        {order.map((team) => (
          <Scoreboard
            key={team}
            title={teamNames[team]}
            rounds={team === "A" ? match.score_a : match.score_b}
            players={match.players.filter((p) => p.team === team)}
            selected={player.player_id}
            onPick={onPick}
          />
        ))}
        <p className="muted">Pulsa un jugador para ver su resumen.</p>
      </section>
    </div>
  );
}

interface ScoreboardProps {
  title: string;
  rounds: number;
  players: MatchPlayer[];
  selected: string;
  onPick: (player: string) => void;
}

function Scoreboard({ title, rounds, players, selected, onPick }: ScoreboardProps) {
  return (
    <table className="scoreboard">
      <thead>
        <tr>
          <th>
            {title} <span className="num">{rounds}</span>
          </th>
          <th className="num">K</th>
          <th className="num">D</th>
          <th className="num">A</th>
          <th className="num">ADR</th>
          <th className="num">KAST</th>
          <th className="num">HS</th>
        </tr>
      </thead>
      <tbody>
        {players.map((p) => (
          <tr key={p.player_id} className="link" data-selected={p.player_id === selected} onClick={() => onPick(p.player_id)}>
            <td>
              <button className="name" aria-pressed={p.player_id === selected}>
                {p.name}
              </button>
            </td>
            <td className="num">{p.kills}</td>
            <td className="num">{p.deaths}</td>
            <td className="num">{p.assists}</td>
            <td className="num">{oneDecimal(p.adr)}</td>
            <td className="num">{percent(p.kast)}</td>
            <td className="num">{percent(p.hs_pct)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
