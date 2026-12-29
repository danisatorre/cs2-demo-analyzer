"""Modelo de partida, independiente de awpy.

Los identificadores de jugador son texto: el SteamID64, o ``BOT:<nombre>`` para los bots.
Los bandos son ``T`` y ``CT``. Los equipos son ``A`` (empieza de CT) y ``B`` (empieza de T).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import polars as pl

UNITS_TO_METERS = 0.0254
UTILITY_WEAPONS = frozenset({"hegrenade", "inferno", "molotov", "incgrenade"})

ROUNDS = {
    "round": pl.Int32,
    "start_tick": pl.Int32,
    "freeze_end_tick": pl.Int32,
    "end_tick": pl.Int32,  # se decide la ronda
    "close_tick": pl.Int32,  # empieza la siguiente (incluye los segundos posteriores al final)
    "winner": pl.String,
    "reason": pl.String,
    "ct_team": pl.String,
    "winner_team": pl.String,
}
ROUND_PLAYERS = {
    "round": pl.Int32,
    "player_id": pl.String,
    "name": pl.String,
    "side": pl.String,
    "team": pl.String,
    "equipment_value": pl.Int32,
    "money": pl.Int32,
}
_ACTORS = {
    "attacker_id": pl.String,
    "attacker_side": pl.String,
    "victim_id": pl.String,
    "victim_side": pl.String,
}
KILLS = {
    "round": pl.Int32,
    "tick": pl.Int32,
    **_ACTORS,
    "assister_id": pl.String,
    "assister_side": pl.String,
    "assist_flash": pl.Boolean,
    "weapon": pl.String,
    "headshot": pl.Boolean,
    "attacker_x": pl.Float32,
    "attacker_y": pl.Float32,
    "attacker_z": pl.Float32,
    "victim_x": pl.Float32,
    "victim_y": pl.Float32,
    "victim_z": pl.Float32,
    "distance_m": pl.Float64,
    "through_smoke": pl.Boolean,
    "penetrated": pl.Int32,  # objetos que atravesó la bala
}
DAMAGES = {
    "round": pl.Int32,
    "tick": pl.Int32,
    **_ACTORS,
    "weapon": pl.String,
    "hitgroup": pl.String,
    "damage": pl.Int32,  # limitado a la vida que le quedaba a la víctima
}
BLINDS = {"round": pl.Int32, "tick": pl.Int32, **_ACTORS, "duration": pl.Float64}
THROWS = {
    "round": pl.Int32,
    "tick": pl.Int32,
    "player_id": pl.String,
    "side": pl.String,
    "type": pl.String,  # flash, he, smoke, molotov, decoy
}
# Bomba y, en los mapas cs_, rehenes (hostage_pickup, hostage_drop, hostage_rescue).
BOMB = {
    "round": pl.Int32,
    "tick": pl.Int32,
    "event": pl.String,
    "player_id": pl.String,
    "site": pl.String,
    "x": pl.Float32,
    "y": pl.Float32,
    "z": pl.Float32,
}
# Recorrido de cada granada en el aire, del lanzamiento a la detonación.
TRAJECTORIES = {
    "round": pl.Int32,
    "grenade": pl.Int32,  # número de granada dentro de la partida
    "tick": pl.Int32,
    "player_id": pl.String,
    "side": pl.String,
    "type": pl.String,  # como en THROWS
    "x": pl.Float32,
    "y": pl.Float32,
    "z": pl.Float32,
}
# Dónde y cuánto actúa cada granada. HE y flash son instantáneas; los señuelos no tienen efecto.
EFFECTS = {
    "round": pl.Int32,
    "tick": pl.Int32,
    "end_tick": pl.Int32,
    "player_id": pl.String,
    "side": pl.String,
    "type": pl.String,
    "x": pl.Float32,
    "y": pl.Float32,
    "z": pl.Float32,
}
POSITIONS = {
    "round": pl.Int32,
    "tick": pl.Int32,
    "player_id": pl.String,
    "side": pl.String,
    "x": pl.Float32,
    "y": pl.Float32,
    "z": pl.Float32,
    "yaw": pl.Float32,
    "pitch": pl.Float32,
    "crouched": pl.Boolean,
    "health": pl.Int32,
    "weapon": pl.String,
    "has_bomb": pl.Boolean,
}
# Puntería tick a tick antes del primer disparo de cada enfrentamiento en que el atacante acierta.
AIM = {
    "encounter": pl.Int32,
    "round": pl.Int32,
    "tick": pl.Int32,
    "shot_tick": pl.Int32,  # primer disparo de la ráfaga que acierta
    "player_id": pl.String,
    "victim_id": pl.String,
    "weapon": pl.String,
    "x": pl.Float32,
    "y": pl.Float32,
    "z": pl.Float32,
    "yaw": pl.Float32,
    "pitch": pl.Float32,
    "crouched": pl.Boolean,
    "victim_x": pl.Float32,
    "victim_y": pl.Float32,
    "victim_z": pl.Float32,
    "victim_crouched": pl.Boolean,
}
# Disparos de armas de fuego, con la dirección de la mirada.
SHOTS = {
    "round": pl.Int32,
    "tick": pl.Int32,
    "player_id": pl.String,
    "weapon": pl.String,
    "yaw": pl.Float32,
    "pitch": pl.Float32,
}


@dataclass(frozen=True)
class MatchInfo:
    file_name: str
    sha256: str
    map_name: str
    tick_rate: float
    played_at: datetime
    played_at_source: str  # "match_id" (estimada) o "file" (fecha del archivo)
    server_name: str | None
    parser_version: str


@dataclass(frozen=True)
class ParsedMatch:
    info: MatchInfo
    rounds: pl.DataFrame
    round_players: pl.DataFrame
    kills: pl.DataFrame
    damages: pl.DataFrame
    blinds: pl.DataFrame
    throws: pl.DataFrame
    bomb: pl.DataFrame
    effects: pl.DataFrame
    positions: pl.DataFrame
    trajectories: pl.DataFrame
    aim: pl.DataFrame
    shots: pl.DataFrame

    @property
    def score(self) -> dict[str, int]:
        winners = self.rounds["winner_team"].to_list()
        return {team: winners.count(team) for team in ("A", "B")}

    def names(self) -> dict[str, str]:
        """Último nombre visto de cada jugador."""
        rows = self.round_players.sort("round").select("player_id", "name").iter_rows()
        return dict(rows)
