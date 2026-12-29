import { useState } from "react";
import type { Player } from "../api";
import { Dialog } from "./Dialog";
import { Notice } from "./Notice";

interface Props {
  players: Player[];
  current: string | null;
  onPick: (player: string) => Promise<void>;
  onClose?: () => void;
}

export function PlayerPicker({ players, current, onPick, onClose }: Props) {
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const wanted = search.trim().toLocaleLowerCase();
  const found = players.filter((p) => p.name.toLocaleLowerCase().includes(wanted) || p.player_id.includes(wanted));
  return (
    <Dialog title="¿Quién eres?" onClose={onClose}>
      <p className="muted">Los resúmenes y duelos se verán desde este jugador. Arriba, los que más se repiten.</p>
      <input
        type="search"
        placeholder="Buscar por nombre o SteamID64"
        aria-label="Buscar jugador"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        autoFocus
      />
      {error && <Notice tone="bad">{error}</Notice>}
      <ul className="picker">
        {found.map((p) => (
          <li key={p.player_id}>
            <button
              aria-pressed={p.player_id === current}
              onClick={() => onPick(p.player_id).catch((e: Error) => setError(e.message))}
            >
              <span>{p.name}</span>
              <span className="muted num">{p.matches === 1 ? "1 partida" : `${p.matches} partidas`}</span>
            </button>
          </li>
        ))}
        {found.length === 0 && <li className="muted">Ningún jugador coincide.</li>}
      </ul>
      {onClose && (
        <div className="actions">
          <button onClick={onClose}>Cancelar</button>
        </div>
      )}
    </Dialog>
  );
}
