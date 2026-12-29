import { useState } from "react";
import { api, type MatchDetail, type MatchPlayer, type PlayerSuspicion, type Team } from "../api";
import { Notice } from "../components/Notice";
import { clock } from "../format";
import { useLoad } from "../hooks";
import { describeMoment, describeSignal, reactionLevel, scoreLevel } from "../suspicion";

interface Props {
  match: MatchDetail;
  player: MatchPlayer;
  teamNames: Record<Team, string>;
  onPick: (player: string) => void;
}

export function Suspicion({ match, player, teamNames, onPick }: Props) {
  const { data, error, reload } = useLoad(() => api.suspicion(match.id), [match.id]);
  if (error) return <Notice tone="bad">{error}</Notice>;
  if (!data) return <p className="muted">Analizando la puntería de los jugadores…</p>;
  const byId = new Map(data.players.map((p) => [p.player_id, p]));
  const mine = byId.get(player.player_id);
  const order: Team[] = match.player_team === "B" ? ["B", "A"] : ["A", "B"];
  return (
    <>
      <p className="lead">
        Cuánto se sale cada jugador de lo normal, de 0 a 100.{" "}
        <span className="muted">
          No es la probabilidad de que haga trampas ni una prueba: sirve para saber qué jugadas revisar. Un jugador muy
          bueno puede puntuar alto y unas trampas discretas pueden no notarse.
        </span>
      </p>
      {!data.geometry && <DownloadGeometry map={match.map_name} onDone={reload} />}
      <div className="summary">
        <section>
          <h2>Todos los jugadores</h2>
          {order.map((team) => (
            <table key={team} className="scoreboard">
              <thead>
                <tr>
                  <th>{teamNames[team]}</th>
                  <th className="num">Reacción</th>
                  <th className="num">Índice</th>
                </tr>
              </thead>
              <tbody>
                {match.players
                  .filter((p) => p.team === team && byId.has(p.player_id))
                  .map((p) => (
                    <Row
                      key={p.player_id}
                      name={p.name}
                      data={byId.get(p.player_id)!}
                      selected={p.player_id === player.player_id}
                      onPick={() => onPick(p.player_id)}
                    />
                  ))}
              </tbody>
            </table>
          ))}
          <p className="legend muted">
            <span>
              <i className="key good" /> Reacción normal
            </span>
            <span>
              <i className="key bad" /> Muy baja: menos de 280 ms de mediana
            </span>
            <span>
              <i className="key unknown" /> Menos de 8 reacciones medidas
            </span>
          </p>
        </section>
        {mine && <Detail matchId={match.id} name={player.name} data={mine} />}
      </div>
    </>
  );
}

function Row({ name, data, selected, onPick }: { name: string; data: PlayerSuspicion; selected: boolean; onPick: () => void }) {
  const { tone, word } = reactionLevel(data.reaction);
  return (
    <tr className="link" data-selected={selected} onClick={onPick}>
      <td>
        <button className="name" aria-pressed={selected}>
          {name}
        </button>
      </td>
      <td className={`num reaction ${tone}`}>
        {data.reaction && <strong>{Math.round(data.reaction.ms)} ms</strong>}
        <small>{word}</small>
      </td>
      <td className="num">
        <strong>{data.score ?? "–"}</strong>
        <small>{scoreLevel(data.score)}</small>
      </td>
    </tr>
  );
}

function Detail({ matchId, name, data }: { matchId: number; name: string; data: PlayerSuspicion }) {
  return (
    <section>
      <h2>{name}</h2>
      <div className="suspicion-score">
        <p>
          <strong className="num">{data.score ?? "–"}</strong>
          {data.score !== null && <span className="muted"> de 100</span>}
        </p>
        <p>
          {scoreLevel(data.score)}
          <small>
            {data.confidence && `Confianza ${data.confidence === "medium" ? "media" : "baja"}: `}
            {data.encounters} {data.encounters === 1 ? "enfrentamiento" : "enfrentamientos"} en esta partida
          </small>
        </p>
        <div className="meter" aria-hidden="true">
          <i style={{ width: `${data.score ?? 0}%` }} />
        </div>
      </div>
      <table>
        <thead>
          <tr>
            <th>Señal</th>
            <th className="num">Valor</th>
            <th className="num">Lo corriente</th>
            <th className="num">Suma</th>
          </tr>
        </thead>
        <tbody>
          {data.signals.map((signal) => {
            const { title, about, value, usual, unit } = describeSignal(signal);
            return (
              <tr key={signal.rule}>
                <td>
                  {title}
                  <small>{about}</small>
                </td>
                <td className="num">
                  {value}
                  <small>
                    {signal.samples} {unit}
                  </small>
                </td>
                <td className="num muted">{usual}</td>
                <td className="num">{signal.enough ? signal.points : <span className="muted">Pocos datos</span>}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <h3>Jugadas para revisar</h3>
      {data.moments.length === 0 ? (
        <p className="muted">Ninguna.</p>
      ) : (
        <>
          <p className="muted">Sueltas son normales: casi todos los jugadores tienen alguna.</p>
          <ul className="moments">
            {data.moments.map((moment) => (
              <li key={`${moment.tick}-${moment.rule}-${moment.rival}`}>
                <a href={`#/partidas/${matchId}/rondas/${moment.round}`} className="num">
                  Ronda {moment.round}, {clock(moment.second)}
                </a>
                <span>{describeMoment(moment)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function DownloadGeometry({ map, onDone }: { map: string; onDone: () => void }) {
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const start = () => {
    setWorking(true);
    setError(null);
    api
      .downloadGeometry(map)
      .then(onDone, (reason: Error) => setError(reason.message))
      .finally(() => setWorking(false));
  };
  return (
    <section className="empty compact">
      <h2>Falta la geometría 3D de los mapas</h2>
      <p>
        Sin ella no se sabe cuándo se ve a un rival, así que faltan el tiempo de reacción y el seguimiento a través de
        paredes. Se descarga una vez para todos los mapas, unos 47 MB, desde el proyecto awpy-data en GitHub.
      </p>
      {error && <Notice tone="bad">{error}</Notice>}
      <button className="primary" onClick={start} disabled={working}>
        {working ? "Descargando…" : "Descargar geometría"}
      </button>
    </section>
  );
}
