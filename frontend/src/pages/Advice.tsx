import { api, type MatchPlayer } from "../api";
import { AdviceList } from "../components/AdviceList";
import { Notice } from "../components/Notice";
import { useLoad } from "../hooks";

export function Advice({ matchId, player }: { matchId: number; player: MatchPlayer }) {
  // La respuesta lleva su jugador para no enseñar los consejos de otro mientras carga.
  const { data, error } = useLoad(
    () => api.advice(matchId, player.player_id).then((points) => ({ points, player: player.player_id })),
    [matchId, player.player_id],
  );
  if (error) return <Notice tone="bad">{error}</Notice>;
  if (data?.player !== player.player_id) return null;
  const { points } = data;
  const clear = points.filter((p) => p.clear).length;
  return (
    <>
      <p className="lead">
        En qué falla {player.name} más que sus compañeros en esta partida, de más a menos importante.{" "}
        <span className="muted">
          Son {player.rounds} rondas, una muestra pequeña: da más peso a lo que se repita en{" "}
          <a href="#/evolucion">Evolución</a>.
        </span>
      </p>
      {clear === 0 && (
        <Notice>
          {points.length === 0
            ? "No hay nada en lo que falle más que sus compañeros."
            : "No hay diferencias claras con sus compañeros. Estas son las mayores."}
        </Notice>
      )}
      <AdviceList
        points={points}
        evidence={(point) => (
          <>
            <span className="muted">{point.rounds.length === 1 ? "Ronda" : "Rondas"}</span>
            {point.rounds.map((round) => (
              <a key={round} className="num" href={`#/partidas/${matchId}/rondas/${round}`} aria-label={`Ver la ronda ${round}`}>
                {round}
              </a>
            ))}
          </>
        )}
      />
    </>
  );
}
