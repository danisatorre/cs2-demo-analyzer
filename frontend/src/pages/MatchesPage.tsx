import type { MatchRow } from "../api";
import { ImportPanel } from "../components/ImportPanel";
import { chooseDemos, chooseFolder } from "../desktop";
import { mapName, oneDecimal, percent, RESULT, score, shortDate, shortTime } from "../format";
import type { Imports } from "../hooks";

interface Props {
  matches: MatchRow[];
  imports: Imports;
  me: string | null;
}

export function MatchesPage({ matches, imports, me }: Props) {
  const buttons = (
    <div className="actions">
      <button className="primary" onClick={() => void imports.pick(chooseDemos)}>
        Elegir demos
      </button>
      <button onClick={() => void imports.pick(chooseFolder)}>Elegir carpeta</button>
    </div>
  );
  if (matches.length === 0) {
    return (
      <>
        <section className="empty">
          <h1>Arrastra aquí tus demos</h1>
          <p>
            Vale un archivo .dem, varios o una carpeta entera. Se analizan en este equipo y los originales no se
            modifican.
          </p>
          {buttons}
        </section>
        <ImportPanel imports={imports} />
      </>
    );
  }
  return (
    <>
      <div className="page-head">
        <h1>Partidas</h1>
        {buttons}
      </div>
      <ImportPanel imports={imports} />
      <div className="scroll">
        <table className="matches">
          <thead>
            <tr>
              <th>Mapa</th>
              <th>Resultado</th>
              <th className="num">K / D / A</th>
              <th className="num">ADR</th>
              <th className="num">KAST</th>
              <th className="num">Headshots</th>
              <th>Fecha</th>
            </tr>
          </thead>
          <tbody>
            {matches.map((match) => (
              <Row key={match.id} match={match} />
            ))}
          </tbody>
        </table>
      </div>
      {me && matches.some((m) => !m.stats) && (
        <p className="muted">En las partidas sin estadísticas no apareces como jugador.</p>
      )}
    </>
  );
}

function Row({ match }: { match: MatchRow }) {
  const [own, rival] = score(match);
  const { stats } = match;
  const href = `#/partidas/${match.id}`;
  return (
    <tr className="link" onClick={() => (location.hash = href)}>
      <td>
        <a href={href} className="map">
          {mapName(match.map_name)}
        </a>
        {match.outdated && <span className="tag">Vuelve a importar la demo para actualizarla</span>}
      </td>
      <td>
        <span className={`result ${match.result ?? "none"}`}>
          <strong className="num">
            {own}–{rival}
          </strong>
          {match.result && ` ${RESULT[match.result]}`}
        </span>
      </td>
      <td className="num">{stats ? `${stats.kills} / ${stats.deaths} / ${stats.assists}` : "–"}</td>
      <td className="num">{stats ? oneDecimal(stats.adr) : "–"}</td>
      <td className="num">{stats ? percent(stats.kast) : "–"}</td>
      <td className="num">{stats ? percent(stats.hs_pct) : "–"}</td>
      <td className="muted">
        {shortDate(match.played_at)}, {shortTime(match.played_at)}
      </td>
    </tr>
  );
}
