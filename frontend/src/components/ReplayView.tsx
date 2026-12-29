import { type ReactNode, useEffect, useMemo, useState } from "react";
import type { Effect, GrenadeType, Level, MatchPlayer, Replay, Round, Side, Team, Track } from "../api";
import { clock } from "../format";
import { bombAt, carriesHostage, flightAt, indexAt, lastPlace, type Place, poseAt } from "../replay";
import { LEVEL_NAMES, RadarFrame } from "./RadarFrame";
import { type Live, RoundEvents, RoundTeams } from "./RoundPanel";

const SPEEDS = [0.5, 1, 2, 4];
/** Al saltar a un suceso se empieza un poco antes para ver cómo se llegó a él. */
const LEAD = 3;
const GRENADES: Record<GrenadeType, string> = {
  flash: "Flash",
  he: "HE",
  smoke: "Humo",
  molotov: "Fuego",
  decoy: "Señuelo",
};

interface Props {
  replay: Replay;
  round: Round;
  player: MatchPlayer;
  names: Map<string, string>;
  teamNames: Record<Team, string>;
  speed: number;
  onSpeed: (speed: number) => void;
  head: ReactNode;
}

export function ReplayView({ replay, round, player, names, teamNames, speed, onSpeed, head }: Props) {
  const { time, playing, seek, toggle } = usePlayback(replay.close, speed);
  const sample = Math.max(0, indexAt(replay.times, time));
  // El panel solo cambia con cada muestra, no con cada fotograma.
  const live = useMemo(() => {
    const states = new Map<string, Live>();
    for (const p of replay.players) {
      const health = p.health[sample];
      if (p.u[sample] != null && health != null) states.set(p.player_id, { health, weapon: p.weapon[sample] ?? null });
    }
    return states;
  }, [replay, sample]);
  const second = replay.times[sample] ?? 0;
  const panel = useMemo(
    () => (
      <>
        <RoundTeams round={round} player={player} names={names} teamNames={teamNames} live={live} />
        <RoundEvents round={round} names={names} time={second} onSeek={(s) => seek(s - LEAD)} />
      </>
    ),
    // `names` y `teamNames` se crean en cada dibujado, pero no cambian dentro de una partida.
    [round, player, live, second, seek],
  );
  const { levels, map_name } = replay.radar;
  return (
    <div className="map-layout replay">
      <div className="stage">
        <div className={`radars ${levels.length > 1 ? "two" : ""}`}>
          {levels.map((level) => (
            <RadarFrame key={level} map={map_name} level={level} caption={levels.length > 1 ? LEVEL_NAMES[level] : undefined}>
              <Scene replay={replay} time={time} level={level} chosen={player.player_id} />
            </RadarFrame>
          ))}
        </div>
        <div className="transport">
          <button className="primary" onClick={toggle}>
            {playing ? "Pausar" : time >= replay.close ? "Repetir" : "Reproducir"}
          </button>
          <div className="scrub">
            <div className="scrub-marks" aria-hidden="true">
              {round.kills.map((k, i) => (
                <i key={i} className={`key ${k.attacker_side?.toLowerCase() ?? "none"}`} style={at(k.second, replay.close)} />
              ))}
            </div>
            <input
              type="range"
              min={0}
              max={replay.close}
              step="any"
              value={time}
              onChange={(e) => seek(Number(e.target.value))}
              aria-label="Momento de la ronda"
              aria-valuetext={clock(time)}
            />
          </div>
          <span className="num">
            {clock(time)} <span className="muted">/ {clock(replay.close)}</span>
          </span>
          <div className="segments" role="group" aria-label="Velocidad">
            {SPEEDS.map((s) => (
              <button key={s} aria-pressed={s === speed} onClick={() => onSpeed(s)}>
                {String(s).replace(".", ",")}×
              </button>
            ))}
          </div>
        </div>
        <p className="legend muted">
          <span>Espacio: reproducir o pausar. Flechas: 5 segundos.</span>
          <span>Humo y fuego: posición y duración reales, tamaño aproximado.</span>
        </p>
      </div>
      <aside>
        {head}
        {panel}
      </aside>
    </div>
  );
}

const at = (second: number, total: number) => ({ left: `calc(8px + (100% - 16px) * ${Math.min(1, second / total)})` });

function usePlayback(length: number, speed: number) {
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (!playing) return;
    let previous = performance.now();
    let frame = requestAnimationFrame(function step(now) {
      // Si la ventana ha estado oculta no se salta de golpe todo ese rato.
      const elapsed = Math.min(0.1, (now - previous) / 1000);
      previous = now;
      setTime((t) => Math.min(length, t + elapsed * speed));
      frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [playing, speed, length]);

  const ended = time >= length;
  useEffect(() => {
    if (ended) setPlaying(false);
  }, [ended]);

  const actions = useMemo(() => {
    const move = (change: (t: number) => number) => setTime((t) => Math.min(length, Math.max(0, change(t))));
    return { move, seek: (to: number) => move(() => to) };
  }, [length]);
  const toggle = () => {
    if (ended) actions.seek(0);
    setPlaying(ended || !playing);
  };

  useEffect(() => {
    const press = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.altKey || e.metaKey || document.querySelector("dialog[open]")) return;
      const focus = (e.target as HTMLElement).tagName;
      if (e.key === " " && !["BUTTON", "SELECT", "A"].includes(focus)) toggle();
      else if (e.key === "ArrowLeft" && focus !== "SELECT") actions.move((t) => t - 5);
      else if (e.key === "ArrowRight" && focus !== "SELECT") actions.move((t) => t + 5);
      else return;
      e.preventDefault();
    };
    addEventListener("keydown", press);
    return () => removeEventListener("keydown", press);
  });

  return { time, playing, seek: actions.seek, toggle };
}

const place = ({ u, v }: { u: number; v: number }) => `translate(${u * 1000} ${v * 1000})`;
const sideClass = (side: Side | null) => side?.toLowerCase() ?? "none";

interface SceneProps {
  replay: Replay;
  time: number;
  level: Level;
  chosen: string;
}

function Scene({ replay, time, level, chosen }: SceneProps) {
  const here = (p: Place) => p.level === level;
  const bomb = bombAt(replay.bomb, time);
  const flights = replay.grenades.flatMap((g) => {
    const now = flightAt(g, time);
    return now && here(now.place) ? [{ ...now, grenade: g }] : [];
  });
  // El jugador elegido va el último para que nadie lo tape.
  const players = [...replay.players].sort((a, b) => Number(a.player_id === chosen) - Number(b.player_id === chosen));
  return (
    <>
      {replay.effects.filter(here).map((e, i) => (
        <EffectMark key={i} effect={e} time={time} />
      ))}
      {players.map((p) => (
        <Fallen key={p.player_id} track={p} replay={replay} time={time} level={level} />
      ))}
      {bomb.status !== "carried" && here(bomb.place) && (
        <g transform={place(bomb.place)} className={`bomb ${bomb.status}`}>
          <rect x={-16} y={-10} width={32} height={20} rx={4} />
          <text y={6} textAnchor="middle">
            C4
          </text>
        </g>
      )}
      {players.map((p) => (
        <Person key={p.player_id} track={p} replay={replay} time={time} level={level} chosen={p.player_id === chosen} />
      ))}
      {flights.map(({ grenade, place: now, trail }, i) => (
        <g key={i} className={`flight ${sideClass(grenade.side)}`}>
          <polyline points={trail.map((p) => `${p.u * 1000},${p.v * 1000}`).join(" ")} />
          <circle cx={now.u * 1000} cy={now.v * 1000} r={5} />
          <text x={now.u * 1000 + 10} y={now.v * 1000 - 8}>
            {GRENADES[grenade.type]}
          </text>
        </g>
      ))}
    </>
  );
}

interface PersonProps {
  track: Track;
  replay: Replay;
  time: number;
  level: Level;
}

function Person({ track, replay, time, level, chosen }: PersonProps & { chosen: boolean }) {
  const pose = poseAt(track, replay.times, time);
  if (!pose || pose.level !== level) return null;
  const blind = Math.max(
    0,
    ...replay.blinds
      .filter((b) => b.player_id === track.player_id && b.start <= time)
      .map((b) => 1 - (time - b.start) / b.duration),
  );
  const carries = track.has_bomb[Math.max(0, indexAt(replay.times, time))];
  return (
    <g transform={place(pose)} className={`person ${sideClass(track.side)}`} data-chosen={chosen}>
      {/* En el juego los ángulos crecen hacia la izquierda y en la pantalla hacia la derecha. */}
      <path d="M8-11 24 0 8 11Z" transform={`rotate(${-pose.yaw})`} />
      <circle r={12} />
      {blind > 0 && <circle r={12} className="blinded" opacity={0.35 + 0.65 * blind} />}
      {carries && <rect className="carried" x={-5} y={-4} width={10} height={8} rx={2} />}
      {carriesHostage(replay.bomb, track.player_id, time) && (
        <g className="hostage" transform="translate(0 -26)">
          <rect x={-30} y={-10} width={60} height={20} rx={4} />
          <text y={6} textAnchor="middle">
            Rehén
          </text>
        </g>
      )}
      <text y={31} textAnchor="middle">
        {track.name}
      </text>
    </g>
  );
}

function Fallen({ track, replay, time, level }: PersonProps) {
  if (poseAt(track, replay.times, time)) return null;
  const last = lastPlace(track, replay.times, time);
  if (!last || last.level !== level) return null;
  return <path transform={place(last)} className={`fallen ${sideClass(track.side)}`} d="M-7-7 7 7M7-7-7 7" />;
}

/** Lo que tarda en desvanecerse el destello de una HE o una flash. */
const BURST = 0.5;

function EffectMark({ effect, time }: { effect: Effect; time: number }) {
  const { type, start, end, radius } = effect;
  if (type === "smoke" || type === "molotov") {
    if (time < start || time >= end) return null;
    return <circle transform={place(effect)} r={radius * 1000} className={`effect ${type} ${sideClass(effect.side)}`} />;
  }
  const age = (time - start) / BURST;
  if (age < 0 || age >= 1) return null;
  return (
    <circle
      transform={place(effect)}
      r={radius * 1000 * (0.4 + 0.6 * age)}
      className={`effect ${type}`}
      opacity={1 - age}
    />
  );
}
