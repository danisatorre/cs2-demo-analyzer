import type { MatchPlayer, Round, RoundKill, RoundPlayer, Team } from "../api";
import { clock, money, weaponName } from "../format";

export interface Live {
  health: number;
  weapon: string | null;
}

interface TeamsProps {
  round: Round;
  player: MatchPlayer;
  names: Map<string, string>;
  teamNames: Record<Team, string>;
  /** Vida y arma en el momento que muestra la repetición; sin entrada si está muerto. */
  live?: Map<string, Live>;
}

/** Economía de cada equipo y, durante la repetición, el estado de sus jugadores. */
export function RoundTeams({ round, player, names, teamNames, live }: TeamsProps) {
  const order: Team[] = player.team === "A" ? ["A", "B"] : ["B", "A"];
  const total = (players: RoundPlayer[], key: "equipment_value" | "money") =>
    players.reduce((sum, p) => sum + (p[key] ?? 0), 0);
  return (
    <div className="round-teams">
      {order.map((team) => {
        const players = round.players.filter((p) => p.team === team);
        const side = round.ct_team === team ? "CT" : "T";
        return (
          <section key={team}>
            <h3>
              <i className={`key ${side.toLowerCase()}`} /> {teamNames[team]}, {side}
            </h3>
            <p className="muted">
              Equipamiento <span className="num">{money(total(players, "equipment_value"))}</span>
              <br />
              Sin gastar <span className="num">{money(total(players, "money"))}</span>
            </p>
            <ul>
              {players.map((p) => {
                const state = live?.get(p.player_id);
                return (
                  <li key={p.player_id} data-dead={live !== undefined && !state}>
                    <span className={p.player_id === player.player_id ? "label chosen" : "label"}>
                      {names.get(p.player_id)}
                    </span>
                    <span className="num">{p.equipment_value === null ? "–" : money(p.equipment_value)}</span>
                    {live && (
                      <>
                        <span className="health">
                          <i className={side.toLowerCase()} style={{ width: `${state?.health ?? 0}%` }} />
                        </span>
                        <small>{state ? `${state.health} · ${held(state.weapon)}` : "Muerto"}</small>
                      </>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

const held = (weapon: string | null) => (weapon ? weaponName(weapon.replace(/^weapon_/, "")) : "sin arma");

const OBJECTIVES: Record<string, { text: string; side: "CT" | "T" }> = {
  finish_plant: { text: "plantó la bomba", side: "T" },
  defuse: { text: "desactivó la bomba", side: "CT" },
  hostage_pickup: { text: "recogió a un rehén", side: "CT" },
  hostage_drop: { text: "soltó al rehén", side: "CT" },
  hostage_rescue: { text: "rescató a un rehén", side: "CT" },
};

interface EventsProps {
  round: Round;
  names: Map<string, string>;
  /** Momento actual de la repetición; lo posterior sale atenuado. */
  time?: number;
  onSeek?: (second: number) => void;
}

export function RoundEvents({ round, names, time, onSeek }: EventsProps) {
  const name = (id: string | null) => (id && names.get(id)) || "Alguien";
  const events = [
    ...round.kills.map((k) => ({ second: k.second, side: k.attacker_side, title: killTitle(k, name), detail: killDetail(k, name) })),
    ...round.bomb.flatMap((b) => {
      const what = OBJECTIVES[b.event];
      if (!what) return [];
      const title = `${name(b.player_id)} ${what.text}`;
      return [{ second: b.second, side: what.side, title, detail: b.event === "finish_plant" && b.site ? `Zona ${b.site}` : "" }];
    }),
  ].sort((a, b) => a.second - b.second);
  if (events.length === 0) return <p className="muted">Sin kills ni objetivos en esta ronda.</p>;
  return (
    <ol className="timeline" aria-label="Qué pasó">
      {events.map((e, i) => {
        const content = (
          <>
            <span className="num muted">{clock(e.second)}</span>
            <i className={`key ${e.side?.toLowerCase() ?? "none"}`} />
            <span>
              {e.title}
              {e.detail && <small>{e.detail}</small>}
            </span>
          </>
        );
        return (
          <li key={i} data-ahead={time !== undefined && e.second > time}>
            {onSeek ? <button onClick={() => onSeek(e.second)}>{content}</button> : <div>{content}</div>}
          </li>
        );
      })}
    </ol>
  );
}

type Name = (id: string | null) => string;

function killTitle(k: RoundKill, name: Name): string {
  if (k.attacker_id === null || k.attacker_id === k.victim_id) return `Murió ${name(k.victim_id)}`;
  if (k.attacker_side === k.victim_side) return `${name(k.attacker_id)} mató a su compañero ${name(k.victim_id)}`;
  return `${name(k.attacker_id)} mató a ${name(k.victim_id)}`;
}

function killDetail(k: RoundKill, name: Name): string {
  const how = k.weapon === "world" ? "Caída, bomba o desconexión" : weaponName(k.weapon);
  const help = k.assister_id && `${k.assist_flash ? "flash" : "asistencia"} de ${name(k.assister_id)}`;
  return [how, k.headshot && "headshot", help].filter(Boolean).join(", ");
}
