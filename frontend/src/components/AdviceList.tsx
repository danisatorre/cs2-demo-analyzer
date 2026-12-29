import type { ReactNode } from "react";
import { describe } from "../advice";
import type { AdvicePoint } from "../api";
import { percent } from "../format";

interface Props<T extends AdvicePoint> {
  points: T[];
  who?: string;
  /** Dónde se ve cada punto: las rondas o las partidas. */
  evidence: (point: T) => ReactNode;
}

export function AdviceList<T extends AdvicePoint>({ points, who = "Jugador", evidence }: Props<T>) {
  return (
    <ol className="advice">
      {points.map((point) => {
        const { title, fact, tip } = describe(point);
        return (
          <li key={point.rule}>
            <Comparison who={who} own={point.rate} mates={point.mates_rate} />
            <div>
              <h3>{title}</h3>
              <p>{fact}.</p>
              <p>{tip}</p>
              <div className="evidence">{evidence(point)}</div>
              {!point.clear && <p className="warn">La diferencia es pequeña: puede ser casualidad.</p>}
              {point.small && <p className="warn">Muestra pequeña: solo {point.chances} ocasiones.</p>}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function Comparison({ who, own, mates }: { who: string; own: number; mates: number }) {
  return (
    <dl className="comparison">
      <div>
        <dt>{who}</dt>
        <dd className="num">{percent(own)}</dd>
        <i style={{ width: `${own}%` }} />
      </div>
      <div className="mates">
        <dt>Compañeros</dt>
        <dd className="num">{percent(mates)}</dd>
        <i style={{ width: `${mates}%` }} />
      </div>
    </dl>
  );
}
