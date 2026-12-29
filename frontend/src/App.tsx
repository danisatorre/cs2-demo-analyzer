import { useState } from "react";
import { api } from "./api";
import { Notice } from "./components/Notice";
import { PlayerPicker } from "./components/PlayerPicker";
import { useDragging, useImports, useLoad, useRoute } from "./hooks";
import { MatchPage } from "./pages/MatchPage";
import { MatchesPage } from "./pages/MatchesPage";
import { ProgressPage } from "./pages/ProgressPage";

export function App() {
  const [section, id, tab, item] = useRoute();
  const matches = useLoad(api.matches, []);
  const players = useLoad(api.players, []);
  const me = useLoad(api.me, []);
  const [picking, setPicking] = useState(false);
  const imports = useImports(() => {
    matches.reload();
    players.reload();
  });
  const dragging = useDragging();

  const error = matches.error ?? players.error ?? me.error;
  const loaded = matches.data && players.data && me.data;
  const myId = me.data?.player_id ?? null;
  const myName = players.data?.find((p) => p.player_id === myId)?.name;
  // Con varias partidas, quien usa la aplicación suele ser quien más se repite: se espera a tenerlas.
  const importing = imports.jobs.some((j) => j.status === "queued" || j.status === "running");
  const enough = !importing || (matches.data?.length ?? 0) >= 3;
  const mustPick = Boolean(loaded && !myId && enough && players.data!.length > 0);

  return (
    <>
      <header className="topbar">
        <a href="#/" className="brand">
          CS2 Demo Analyzer
        </a>
        <nav className="tabs" aria-label="Principal">
          <a href="#/" aria-current={section !== "evolucion" ? "page" : undefined}>
            Partidas
          </a>
          <a href="#/evolucion" aria-current={section === "evolucion" ? "page" : undefined}>
            Evolución
          </a>
        </nav>
        {myName && (
          <button className="quiet" onClick={() => setPicking(true)}>
            {myName} <span className="muted">· Cambiar</span>
          </button>
        )}
      </header>
      <main>
        {error && <Notice tone="bad">{error}</Notice>}
        {loaded &&
          (section === "partidas" && id ? (
            <MatchPage key={id} id={Number(id)} tab={tab} item={item} me={myId} onChanged={matches.reload} />
          ) : section === "evolucion" ? (
            <ProgressPage matches={matches.data!} me={myId} />
          ) : (
            <MatchesPage matches={matches.data!} imports={imports} me={myId} />
          ))}
      </main>
      {(picking || mustPick) && (
        <PlayerPicker
          players={players.data!}
          current={myId}
          onPick={async (player) => {
            await api.setMe(player);
            me.reload();
            matches.reload();
            setPicking(false);
          }}
          onClose={mustPick ? undefined : () => setPicking(false)}
        />
      )}
      {dragging && (
        <div className="dropzone" aria-hidden="true">
          <p>Suelta las demos para importarlas</p>
        </div>
      )}
    </>
  );
}
