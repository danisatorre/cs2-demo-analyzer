import { api, type MatchDetail, type MatchPlayer, type Team, type UtilityTotals } from "../api";
import { Notice } from "../components/Notice";
import { type SideRow, SideTable } from "../components/SideTable";
import { fraction, oneDecimal } from "../format";
import { useLoad } from "../hooks";

const seconds = (value: number) => `${oneDecimal(value)} s`;
const average = (total: number, count: number, unit = "") => (count === 0 ? "–" : `${oneDecimal(total / count)}${unit}`);

const ROWS: SideRow<UtilityTotals>[] = [
  ["Flashes lanzadas", "", (u) => u.flash_thrown],
  ["Flashes útiles", "Cegaron al menos a un rival", (u) => fraction(u.effective_flashes, u.flash_thrown)],
  ["Rivales cegados", "Veces, por breve que fuera", (u) => u.enemies_flashed],
  ["Ceguera a rivales", "Suma de lo que duró cada una", (u) => seconds(u.enemy_blind_s)],
  ["Media por rival cegado", "", (u) => average(u.enemy_blind_s, u.enemies_flashed, " s")],
  ["Compañeros cegados", "Veces y duración total", (u) => `${u.mates_flashed} · ${seconds(u.mate_blind_s)}`],
  ["Cegueras propias", "Veces y duración total", (u) => `${u.self_flashed} · ${seconds(u.self_blind_s)}`],
  ["Granadas HE lanzadas", "", (u) => u.he_thrown],
  ["Daño por HE lanzada", "Solo a rivales", (u) => average(u.he_damage, u.he_thrown)],
  ["Molotov e incendiarias", "Lanzadas", (u) => u.molotov_thrown],
  ["Daño de fuego", "Solo a rivales", (u) => u.fire_damage],
  ["Humos lanzados", "", (u) => u.smoke_thrown],
  ["Señuelos lanzados", "", (u) => u.decoy_thrown],
];

interface Props {
  match: MatchDetail;
  player: MatchPlayer;
  teamNames: Record<Team, string>;
  onPick: (player: string) => void;
}

export function Utility({ match, player, teamNames, onPick }: Props) {
  const { data, error } = useLoad(() => api.utility(match.id), [match.id]);
  if (error) return <Notice tone="bad">{error}</Notice>;
  const mine = data?.find((u) => u.player_id === player.player_id);
  if (!data || !mine) return null;
  const byId = new Map(data.map((u) => [u.player_id, u]));
  const order: Team[] = match.player_team === "B" ? ["B", "A"] : ["A", "B"];
  return (
    <div className="summary">
      <section>
        <h2>{player.name}</h2>
        <SideTable rows={ROWS} total={mine} sides={mine.sides} />
      </section>
      <section>
        <h2>Comparación</h2>
        {order.map((team) => (
          <table key={team} className="scoreboard">
            <thead>
              <tr>
                <th>{teamNames[team]}</th>
                <th className="num">Flash</th>
                <th className="num">Cegados</th>
                <th className="num">HE</th>
                <th className="num">Daño HE</th>
                <th className="num">Molotov</th>
                <th className="num">Daño fuego</th>
                <th className="num">Humo</th>
              </tr>
            </thead>
            <tbody>
              {match.players
                .filter((p) => p.team === team)
                .map((p) => {
                  const u = byId.get(p.player_id)!;
                  return (
                    <tr
                      key={p.player_id}
                      className="link"
                      data-selected={p.player_id === player.player_id}
                      onClick={() => onPick(p.player_id)}
                    >
                      <td>
                        <button className="name" aria-pressed={p.player_id === player.player_id}>
                          {p.name}
                        </button>
                      </td>
                      <td className="num">{u.flash_thrown}</td>
                      <td className="num">{u.enemies_flashed}</td>
                      <td className="num">{u.he_thrown}</td>
                      <td className="num">{u.he_damage}</td>
                      <td className="num">{u.molotov_thrown}</td>
                      <td className="num">{u.fire_damage}</td>
                      <td className="num">{u.smoke_thrown}</td>
                    </tr>
                  );
                })}
            </tbody>
          </table>
        ))}
        <p className="muted">
          «Cegados» son rivales. Puede no coincidir con CS2, que aplica un criterio propio para contarlos.
        </p>
      </section>
    </div>
  );
}
