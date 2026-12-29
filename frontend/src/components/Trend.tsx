import { useEffect, useRef, useState } from "react";
import type { MatchRow } from "../api";
import { mapName, RESULT, score, shortDate } from "../format";
import { labelled, ticks } from "../trend";

const HEIGHT = 340;
const PAD = { top: 20, right: 28, bottom: 34, left: 56 };
const day = new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "short" });

interface Props {
  /** De la más antigua a la más reciente. */
  matches: MatchRow[];
  value: (match: MatchRow) => number | null;
  format: (value: number) => string;
  label: string;
  average: number | null;
}

/** Un punto por partida, en orden. Están a la misma distancia aunque pase más tiempo entre unas y otras. */
export function Trend({ matches, value, format, label, average }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [active, setActive] = useState<number | null>(null);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry!.contentRect.width));
    observer.observe(box.current!);
    return () => observer.disconnect();
  }, []);

  const points = matches.flatMap((match) => {
    const y = value(match);
    return y === null ? [] : [{ match, y }];
  });
  const marks = points.length ? ticks([...points.map((p) => p.y), ...(average === null ? [] : [average])]) : [0, 1];
  const low = marks[0]!;
  const high = marks.at(-1)!;
  const step = (width - PAD.left - PAD.right) / Math.max(1, points.length);
  const x = (i: number) => PAD.left + step * (i + 0.5);
  const y = (v: number) => PAD.top + (1 - (v - low) / (high - low)) * (HEIGHT - PAD.top - PAD.bottom);
  const dates = labelled(points.length, Math.floor((width - PAD.left) / 90));
  const shown = active === null ? undefined : points[active];

  return (
    <div className="trend" ref={box} style={{ height: HEIGHT }}>
      {width > 0 && (
        <svg width={width} height={HEIGHT} role="group" aria-label={`${label} en cada partida`}>
          {marks.map((v) => (
            <g key={v}>
              <line className="grid" x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} />
              <text x={PAD.left - 10} y={y(v) + 5} textAnchor="end">
                {format(v)}
              </text>
            </g>
          ))}
          {average !== null && points.length > 1 && (
            <line className="average" x1={PAD.left} x2={width - PAD.right} y1={y(average)} y2={y(average)} />
          )}
          <polyline points={points.map((p, i) => `${x(i)},${y(p.y)}`).join(" ")} />
          {points.map(({ match, y: v }, i) => (
            <a
              key={match.id}
              href={`#/partidas/${match.id}`}
              aria-label={`${mapName(match.map_name)}, ${shortDate(match.played_at)}: ${label} ${format(v)}`}
              onPointerEnter={() => setActive(i)}
              onPointerLeave={() => setActive(null)}
              onFocus={() => setActive(i)}
              onBlur={() => setActive(null)}
            >
              <rect x={x(i) - step / 2} y={0} width={step} height={HEIGHT} />
              {active === i && <line className="cross" x1={x(i)} x2={x(i)} y1={PAD.top} y2={HEIGHT - PAD.bottom} />}
              <circle className={match.result ?? "none"} cx={x(i)} cy={y(v)} r={active === i ? 8 : 6} />
              {dates.has(i) && (
                <text x={x(i)} y={HEIGHT - 8} textAnchor="middle">
                  {day.format(new Date(match.played_at))}
                </text>
              )}
            </a>
          ))}
        </svg>
      )}
      {shown && (
        <div
          className="tip"
          data-flip={x(active!) > width / 2}
          style={{ left: x(active!), top: Math.min(y(shown.y), HEIGHT - 120) }}
        >
          <strong className="num">{format(shown.y)}</strong> {label}
          <small>
            {mapName(shown.match.map_name)}, {score(shown.match).join("–")}
            {shown.match.result && ` ${RESULT[shown.match.result]}`}
          </small>
          <small>{shortDate(shown.match.played_at)}</small>
        </div>
      )}
    </div>
  );
}
