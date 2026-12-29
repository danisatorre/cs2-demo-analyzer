import { useState } from "react";
import { api, type MatchDetail, type MatchPlayer, type Round, type Side, type Team } from "../api";
import { DownloadRadars } from "../components/DownloadRadars";
import { Notice } from "../components/Notice";
import { ReplayView } from "../components/ReplayView";
import { RoundEvents, RoundTeams } from "../components/RoundPanel";
import { money, roundEnd } from "../format";
import { useLoad } from "../hooks";

interface Props {
  match: MatchDetail;
  player: MatchPlayer;
  teamNames: Record<Team, string>;
  number: number;
}

const other = (side: Side): Side => (side === "CT" ? "T" : "CT");
const sideOf = (round: Round, team: Team): Side => (round.ct_team === team ? "CT" : "T");
const equipment = (round: Round, side: Side) =>
  round.players.reduce((sum, p) => sum + (p.side === side ? (p.equipment_value ?? 0) : 0), 0);

export function Rounds({ match, player, teamNames, number }: Props) {
  const { data: rounds, error } = useLoad(() => api.rounds(match.id), [match.id]);
  const [speed, setSpeed] = useState(1);
  if (error) return <Notice tone="bad">{error}</Notice>;
  if (!rounds) return null;
  const round = rounds.find((r) => r.round === number) ?? rounds[0]!;
  return (
    <>
      <Strip rounds={rounds} current={round.round} match={match} player={player} teamNames={teamNames} />
      <Detail
        key={round.round}
        match={match}
        round={round}
        last={rounds.length}
        player={player}
        teamNames={teamNames}
        speed={speed}
        onSpeed={setSpeed}
      />
    </>
  );
}

interface StripProps {
  rounds: Round[];
  current: number;
  match: MatchDetail;
  player: MatchPlayer;
  teamNames: Record<Team, string>;
}

/** Todas las rondas: equipamiento de cada equipo, resultado y qué hizo el jugador. */
function Strip({ rounds, current, match, player, teamNames }: StripProps) {
  const highest = Math.max(1, ...rounds.flatMap((r) => [equipment(r, "CT"), equipment(r, "T")]));
  const own = player.team;
  return (
    <section className="strip-block">
      <ol className="strip" aria-label="Rondas">
        {rounds.map((round, i) => {
          const side = sideOf(round, own);
          const won = round.winner_team === own;
          const kills = round.kills.filter(
            (k) => k.attacker_id === player.player_id && k.attacker_side !== k.victim_side,
          ).length;
          const died = round.kills.some((k) => k.victim_id === player.player_id);
          const swapped = i > 0 && sideOf(rounds[i - 1]!, own) !== side;
          const values = [side, other(side)].map((s) => [s, equipment(round, s)] as const);
          const text = [
            `Ronda ${round.round}, ${won ? "ganada" : "perdida"} de ${side}`,
            roundEnd(round.reason),
            `equipamiento ${money(values[0]![1])} contra ${money(values[1]![1])}`,
            `${player.name}: ${kills} ${kills === 1 ? "kill" : "kills"}${died ? " y murió" : ""}`,
          ];
          return (
            <li key={round.round} className={swapped ? "swapped" : undefined}>
              <a
                href={`#/partidas/${match.id}/rondas/${round.round}`}
                aria-current={round.round === current ? "true" : undefined}
                aria-label={text.filter(Boolean).join(". ")}
                title={text.filter(Boolean).join("\n")}
              >
                <span className="money-bars">
                  {values.map(([s, value]) => (
                    <i key={s} className={`key ${s.toLowerCase()}`} style={{ height: `${(100 * value) / highest}%` }} />
                  ))}
                </span>
                <span className={`chip num ${won ? "won" : "lost"}`}>{round.round}</span>
                <span className="feats">
                  {kills > 0 && <span className="num">{kills}K</span>}
                  {died && <span className="died">✕</span>}
                </span>
              </a>
            </li>
          );
        })}
      </ol>
      <p className="legend muted">
        <span>
          Barras: equipamiento al acabar la compra, {teamNames[own].toLowerCase()} a la izquierda (
          <i className="key ct" /> CT, <i className="key t" /> T)
        </span>
        <span>
          <i className="chip won" /> Ganada
        </span>
        <span>
          <i className="chip lost" /> Perdida
        </span>
        <span>
          2K, <span className="died">✕</span>: kills y muerte de {player.name}
        </span>
      </p>
    </section>
  );
}

interface DetailProps {
  match: MatchDetail;
  round: Round;
  last: number;
  player: MatchPlayer;
  teamNames: Record<Team, string>;
  speed: number;
  onSpeed: (speed: number) => void;
}

function Detail({ match, round, last, player, teamNames, speed, onSpeed }: DetailProps) {
  const { data, error, reload } = useLoad(() => api.replay(match.id, round.round), [match.id, round.round]);
  const own = player.team;
  const link = (n: number) => `#/partidas/${match.id}/rondas/${n}`;
  const names = new Map(match.players.map((p) => [p.player_id, p.name]));
  const head = (
    <div className="round-head">
      <h2>
        Ronda {round.round}: {round.winner_team === own ? "ganada" : "perdida"} de {sideOf(round, own)}
        {roundEnd(round.reason) && <small>{roundEnd(round.reason)}</small>}
      </h2>
      <nav aria-label="Cambiar de ronda">
        {round.round > 1 && <a href={link(round.round - 1)}>Anterior</a>}
        {round.round < last && <a href={link(round.round + 1)}>Siguiente</a>}
      </nav>
    </div>
  );
  if (data?.radar) {
    return (
      <ReplayView
        replay={data}
        round={round}
        player={player}
        names={names}
        teamNames={teamNames}
        speed={speed}
        onSpeed={onSpeed}
        head={head}
      />
    );
  }
  return (
    <div className="map-layout replay">
      <div className="radars">
        {error && <Notice tone="bad">{error}</Notice>}
        {data && <DownloadRadars map={match.map_name} onDone={reload} />}
        {!data && !error && <div className="radar radar-stack" />}
      </div>
      <aside>
        {head}
        <RoundTeams round={round} player={player} names={names} teamNames={teamNames} />
        <RoundEvents round={round} names={names} />
      </aside>
    </div>
  );
}
