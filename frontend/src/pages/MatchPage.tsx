import { useState } from "react";
import { api, type MatchDetail } from "../api";
import { Dialog } from "../components/Dialog";
import { Notice } from "../components/Notice";
import { localInputValue, mapName, RESULT, score, shortDate, shortTime } from "../format";
import { useLoad } from "../hooks";
import { Advice } from "./Advice";
import { Duels } from "./Duels";
import { MapView } from "./MapView";
import { Rounds } from "./Rounds";
import { Summary } from "./Summary";
import { Suspicion } from "./Suspicion";
import { Utility } from "./Utility";

const DATE_NOTE = {
  match_id: "estimada a partir del nombre de la demo",
  file: "la del archivo, puede no ser la de la partida",
  manual: "corregida por ti",
};

const TABS = [
  ["", "Resumen"],
  ["consejos", "Consejos"],
  ["duelos", "Duelos"],
  ["rondas", "Rondas"],
  ["mapa", "Mapa"],
  ["granadas", "Granadas"],
  ["sospecha", "Sospecha"],
] as const;

interface Props {
  id: number;
  tab: string | undefined;
  /** Lo que va detrás de la pestaña en la dirección: la ronda abierta. */
  item: string | undefined;
  me: string | null;
  onChanged: () => void;
}

export function MatchPage({ id, tab, item, me, onChanged }: Props) {
  const { data: match, error, reload } = useLoad(() => api.match(id), [id, me]);
  const [chosen, setChosen] = useState<string | null>(null);
  const [dialog, setDialog] = useState<"date" | "delete" | null>(null);

  if (error) {
    return (
      <>
        <a href="#/">Volver a partidas</a>
        <Notice tone="bad">{error}</Notice>
      </>
    );
  }
  if (!match) return null;

  const players = match.players;
  const player = players.find((p) => p.player_id === (chosen ?? me)) ?? players[0]!;
  const [own, rival] = score(match);
  const teamNames = teams(match);

  return (
    <>
      <a href="#/" className="back">
        Partidas
      </a>
      <div className="match-head">
        <h1>{mapName(match.map_name)}</h1>
        <p className={`final ${match.result ?? "none"}`}>
          <span className="num">
            {own}–{rival}
          </span>
          {match.result && <span className="word">{RESULT[match.result]}</span>}
        </p>
        <p className="when muted">
          {shortDate(match.played_at)}, {shortTime(match.played_at)} · Fecha {DATE_NOTE[match.played_at_source]}
          <button className="quiet" onClick={() => setDialog("date")}>
            Cambiar fecha
          </button>
          <button className="quiet" onClick={() => setDialog("delete")}>
            Borrar análisis
          </button>
        </p>
      </div>

      <div className="toolbar">
        <nav className="tabs" aria-label="Secciones de la partida">
          {TABS.map(([path, label]) => (
            <a key={path} href={`#/partidas/${id}/${path}`} aria-current={path === (tab ?? "") ? "page" : undefined}>
              {label}
            </a>
          ))}
        </nav>
        <label>
          Jugador
          <select value={player.player_id} onChange={(e) => setChosen(e.target.value)}>
            {(["A", "B"] as const).map((team) => (
              <optgroup key={team} label={teamNames[team]}>
                {players
                  .filter((p) => p.team === team)
                  .map((p) => (
                    <option key={p.player_id} value={p.player_id}>
                      {p.name}
                      {p.player_id === me ? " (tú)" : ""}
                    </option>
                  ))}
              </optgroup>
            ))}
          </select>
        </label>
      </div>

      {tab === "consejos" ? (
        <Advice matchId={id} player={player} />
      ) : tab === "duelos" ? (
        <Duels matchId={id} player={player} players={players} />
      ) : tab === "rondas" ? (
        <Rounds match={match} player={player} teamNames={teamNames} number={Number(item) || 1} />
      ) : tab === "mapa" ? (
        <MapView match={match} player={player} />
      ) : tab === "granadas" ? (
        <Utility match={match} player={player} teamNames={teamNames} onPick={setChosen} />
      ) : tab === "sospecha" ? (
        <Suspicion match={match} player={player} teamNames={teamNames} onPick={setChosen} />
      ) : (
        <Summary match={match} player={player} teamNames={teamNames} onPick={setChosen} />
      )}

      {dialog === "date" && (
        <DateDialog
          match={match}
          onClose={() => setDialog(null)}
          onSaved={() => {
            setDialog(null);
            reload();
            onChanged();
          }}
        />
      )}
      {dialog === "delete" && (
        <DeleteDialog
          match={match}
          onClose={() => setDialog(null)}
          onDeleted={() => {
            onChanged();
            location.hash = "#/";
          }}
        />
      )}
    </>
  );
}

function teams(match: MatchDetail) {
  if (match.player_team === "A") return { A: "Tu equipo", B: "Rivales" };
  if (match.player_team === "B") return { A: "Rivales", B: "Tu equipo" };
  return { A: "Empezó de CT", B: "Empezó de T" };
}

function DateDialog({ match, onClose, onSaved }: { match: MatchDetail; onClose: () => void; onSaved: () => void }) {
  const [value, setValue] = useState(localInputValue(match.played_at));
  const [error, setError] = useState<string | null>(null);
  return (
    <Dialog title="Cambiar fecha" onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          api.setDate(match.id, new Date(value)).then(onSaved, (reason: Error) => setError(reason.message));
        }}
      >
        <label className="stacked">
          Cuándo se jugó
          <input type="datetime-local" value={value} onChange={(e) => setValue(e.target.value)} required />
        </label>
        {error && <Notice tone="bad">{error}</Notice>}
        <div className="actions">
          <button className="primary">Guardar fecha</button>
          <button type="button" onClick={onClose}>
            Cancelar
          </button>
        </div>
      </form>
    </Dialog>
  );
}

function DeleteDialog({ match, onClose, onDeleted }: { match: MatchDetail; onClose: () => void; onDeleted: () => void }) {
  const [error, setError] = useState<string | null>(null);
  return (
    <Dialog title="¿Borrar este análisis?" onClose={onClose}>
      <p>
        Se quitará la partida de {mapName(match.map_name)} del {shortDate(match.played_at)}. El archivo de la demo no se
        toca y podrás importarlo otra vez.
      </p>
      {error && <Notice tone="bad">{error}</Notice>}
      <div className="actions">
        <button
          className="danger"
          onClick={() => api.deleteMatch(match.id).then(onDeleted, (reason: Error) => setError(reason.message))}
        >
          Borrar análisis
        </button>
        <button onClick={onClose}>Cancelar</button>
      </div>
    </Dialog>
  );
}
