import type { Side } from "../api";

export type SideRow<T> = [label: string, help: string, value: (totals: T) => string | number];

interface Props<T> {
  rows: SideRow<T>[];
  total: T;
  sides: Partial<Record<Side, T>>;
}

/** Las mismas métricas en total, de CT y de T. */
export function SideTable<T>({ rows, total, sides: { CT, T } }: Props<T>) {
  return (
    <table className="by-side">
      <thead>
        <tr>
          <th />
          <th className="num">Total</th>
          <th className="num">
            <i className="key ct" /> CT
          </th>
          <th className="num">
            <i className="key t" /> T
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([label, help, value]) => (
          <tr key={label}>
            <th scope="row">
              {label}
              {help && <small>{help}</small>}
            </th>
            <td className="num total">{value(total)}</td>
            <td className="num">{CT ? value(CT) : "–"}</td>
            <td className="num">{T ? value(T) : "–"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
