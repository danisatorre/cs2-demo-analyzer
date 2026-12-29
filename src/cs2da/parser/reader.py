"""Lectura de demos con awpy. Es el único módulo que conoce su API."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import polars as pl
from awpy import WEAPONS, Demo

from . import model
from .errors import DamagedDemoError, DemoError, EmptyMatchError, NotADemoError
from .normalize import (
    assign_round,
    assign_teams,
    cap_damage,
    clean_rounds,
    estimate_played_at,
    fill_authors,
    fill_sides,
    first_shots,
    hostage_events,
    late_purchases,
    player_id_expr,
    player_slots,
    released,
    side_expr,
    thin_trajectories,
)

SAMPLES_PER_SECOND = 8
TRAJECTORY_POINTS_PER_SECOND = 16
AIM_SECONDS = 3  # cuánto se guarda antes del primer disparo de cada enfrentamiento
LATE_BUY_SECONDS = 20  # en competitivo se puede comprar hasta entonces tras la congelación
_THROW_TYPES = {
    "weapon_flashbang": "flash",
    "weapon_hegrenade": "he",
    "weapon_smokegrenade": "smoke",
    "weapon_molotov": "molotov",
    "weapon_incgrenade": "molotov",
    "weapon_decoy": "decoy",
}
# Recibe la etapa y la fracción completada. awpy no informa del avance dentro de cada etapa.
Progress = Callable[[str, float], None]
_CARRIED_HOSTAGE = "m_pHostageServices.m_hCarriedHostage"
_NO_ENTITY = 0xFFFFFF
_STATS = "m_pActionTrackingServices.m_matchStats."


def file_hash(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def check_format(path: Path) -> None:
    """Descarta deprisa lo que no es una demo de CS2."""
    if not path.is_file():
        raise NotADemoError(f"No existe el archivo «{path.name}».")
    with path.open("rb") as file:
        magic = file.read(8)
    if magic.startswith(b"HL2DEMO"):
        raise NotADemoError("Es una demo de CS:GO. Solo se admiten demos de Counter-Strike 2.")
    if magic != b"PBDEMS2\0":
        raise NotADemoError("El archivo no es una demo de Counter-Strike 2.")


def parse_demo(path: str | Path, on_progress: Progress = lambda stage, fraction: None) -> model.ParsedMatch:
    """Lee una demo completa. No modifica el archivo."""
    path = Path(path)
    check_format(path)
    try:
        return _parse(path, on_progress)
    except (DemoError, MemoryError, KeyboardInterrupt, SystemExit):
        raise
    except BaseException as error:  # el núcleo en Rust puede lanzar PanicException
        raise DamagedDemoError(
            f"La demo está dañada, incompleta o es de una versión no compatible. Detalle: {error}"
        ) from error


def _parse(path: Path, on_progress: Progress) -> model.ParsedMatch:
    on_progress("Leyendo rondas y eventos", 0.1)
    demo = Demo(str(path))
    rounds = clean_rounds(demo.rounds)
    if rounds.is_empty():
        raise EmptyMatchError("La demo no contiene ninguna ronda terminada.")
    # Se piden juntos para que awpy los lea en una sola pasada.
    demo.load("kills", "damages", "blinds", "bomb", "shots", "grenades", "smokes", "fires")

    tick_rate = float(demo.tick_rate)
    on_progress("Leyendo posiciones", 0.4)
    positions = _positions(demo, rounds, tick_rate)
    round_players = _round_players(demo, rounds, positions)
    rounds, round_players = _with_teams(rounds, round_players)

    trajectories = _trajectories(demo, rounds)
    on_progress("Leyendo la puntería", 0.6)
    damages = _damages(demo, rounds, round_players)
    shots = _shots(demo, rounds)

    header = demo.header
    played_at, source = estimate_played_at(path.name, datetime.fromtimestamp(path.stat().st_mtime, UTC))
    info = model.MatchInfo(
        file_name=path.name,
        sha256=file_hash(path),
        map_name=header["map_name"],
        tick_rate=tick_rate,
        played_at=played_at,
        played_at_source=source,
        server_name=header.get("server_name"),
        parser_version=f"awpy {version('awpy')}",
    )
    return model.ParsedMatch(
        info=info,
        rounds=rounds,
        round_players=round_players,
        kills=_kills(demo, rounds, round_players),
        damages=damages,
        blinds=_shape(assign_round(_actors(demo.blinds), rounds), model.BLINDS),
        throws=_throws(demo, rounds),
        bomb=_bomb(demo, rounds),
        effects=_effects(demo, rounds, trajectories),
        positions=_shape(positions, model.POSITIONS),
        trajectories=trajectories,
        aim=_aim(demo, damages, shots, tick_rate),
        shots=shots,
    )


def _shape(frame: pl.DataFrame, schema: dict) -> pl.DataFrame:
    return frame.select(pl.col(name).cast(dtype) for name, dtype in schema.items())


def _actors(frame: pl.DataFrame, *extra: str) -> pl.DataFrame:
    columns = []
    for who in ("attacker", "victim", *extra):
        columns.append(player_id_expr(f"{who}_steamid", f"{who}_name").alias(f"{who}_id"))
        columns.append(side_expr(f"{who}_side").alias(f"{who}_side"))
    return frame.with_columns(columns)


def _complete_authors(demo: Demo, frame: pl.DataFrame, event: str) -> pl.DataFrame:
    """awpy pierde al autor si muere antes que su granada haga daño; el evento original lo conserva."""
    hurt = demo.events["player_hurt"]
    source = hurt if event == "player_hurt" else demo.events[event]
    return fill_authors(frame, source, player_slots(demo.damages, hurt))


def _kills(demo: Demo, rounds: pl.DataFrame, players: pl.DataFrame) -> pl.DataFrame:
    squares = [(pl.col(f"attacker_{a}") - pl.col(f"victim_{a}")).cast(pl.Float64) ** 2 for a in "xyz"]
    frame = _actors(_complete_authors(demo, demo.kills, "player_death"), "assister").with_columns(
        distance_m=(squares[0] + squares[1] + squares[2]).sqrt() * model.UNITS_TO_METERS,
        through_smoke=pl.col("thrusmoke"),
    )
    return _shape(fill_sides(assign_round(frame, rounds), players), model.KILLS)


def _damages(demo: Demo, rounds: pl.DataFrame, players: pl.DataFrame) -> pl.DataFrame:
    frame = _actors(_complete_authors(demo, demo.damages, "player_hurt")).with_columns(
        # Sin arma: caída, bomba o desconexión.
        weapon=pl.when(pl.col("weapon") == "").then(pl.lit("world")).otherwise(pl.col("weapon")),
        hitgroup=pl.col("hitgroup_name"),
    )
    return _shape(cap_damage(fill_sides(assign_round(frame, rounds), players)), model.DAMAGES)


def _shots(demo: Demo, rounds: pl.DataFrame) -> pl.DataFrame:
    frame = demo.shots.with_columns(
        weapon=pl.col("weapon").str.strip_prefix("weapon_"), player_id=player_id_expr("steamid", "name")
    ).filter(pl.col("weapon").is_in(WEAPONS) & pl.col("player_id").is_not_null())
    return _shape(assign_round(frame, rounds), model.SHOTS).sort("tick", "player_id")


def _aim(demo: Demo, damages: pl.DataFrame, shots: pl.DataFrame, tick_rate: float) -> pl.DataFrame:
    """Atacante y víctima en cada tick de los segundos previos al primer disparo de cada enfrentamiento."""
    encounters = first_shots(damages, shots, tick_rate)
    before = round(AIM_SECONDS * tick_rate)
    windows = encounters.with_columns(
        tick=pl.int_ranges(pl.col("shot_tick") - before, pl.col("shot_tick") + 1)
    ).explode("tick")
    if windows.is_empty():
        return pl.DataFrame(schema=model.AIM)
    # Sin filtrar por vida: si el primer disparo mata, en ese tick la víctima ya está a cero.
    state = demo.snapshots(ticks=windows["tick"].unique().sort().to_list()).select(
        pl.col("tick").cast(pl.Int32),
        "x",
        "y",
        "z",
        "yaw",
        "pitch",
        player_id=player_id_expr("steamid", "name"),
        crouched="is_crouched",
    )
    victim = state.select(
        "tick", victim_id="player_id", victim_x="x", victim_y="y", victim_z="z", victim_crouched="crouched"
    )
    frame = windows.with_columns(pl.col("tick").cast(pl.Int32)).join(state, on=["tick", "player_id"])
    return _shape(frame.join(victim, on=["tick", "victim_id"]), model.AIM).sort("encounter", "tick")


def _throws(demo: Demo, rounds: pl.DataFrame) -> pl.DataFrame:
    frame = demo.shots.filter(pl.col("weapon").is_in(list(_THROW_TYPES))).with_columns(
        type=pl.col("weapon").replace_strict(_THROW_TYPES, default=None, return_dtype=pl.String),
        player_id=player_id_expr("steamid", "name"),
        side=side_expr("side"),
    )
    flights = demo.grenades.select(
        "start_tick",
        player_id=player_id_expr("thrower_steamid", "thrower_name"),
        type=pl.col("type").replace("flashbang", "flash"),
    )
    frame = released(frame, flights, round(demo.tick_rate / 2))
    return _shape(assign_round(frame, rounds), model.THROWS)


def _bomb(demo: Demo, rounds: pl.DataFrame) -> pl.DataFrame:
    frame = demo.bomb.with_columns(player_id=player_id_expr("steamid", "name"), site=pl.col("bombsite"))
    events = _shape(assign_round(frame, rounds), model.BOMB)
    if demo.header["map_name"].startswith("cs_"):
        events = pl.concat([events, _hostages(demo, rounds)]).sort("tick")
    return events


def _hostages(demo: Demo, rounds: pl.DataFrame) -> pl.DataFrame:
    """awpy no da eventos de rehenes: se deducen del rehén que lleva cada jugador."""
    ticks = demo.ticks(["name", "X", "Y", "Z", _CARRIED_HOSTAGE])
    carried = ticks.select(
        "tick",
        x="X",
        y="Y",
        z="Z",
        player_id=player_id_expr("steamid", "name"),
        hostage=pl.when(pl.col(_CARRIED_HOSTAGE) != _NO_ENTITY).then(pl.col(_CARRIED_HOSTAGE)),
        site=pl.lit(None, pl.String),
    ).filter(pl.col("player_id").is_not_null())
    rescues = demo.events["hostage_rescued"]["tick"].to_list() if "hostage_rescued" in demo.events.names else []
    events = hostage_events(carried, rescues, round(demo.tick_rate / 4))
    return _shape(assign_round(events, rounds), model.BOMB)


def _trajectories(demo: Demo, rounds: pl.DataFrame) -> pl.DataFrame:
    frame = demo.grenades.with_columns(
        grenade=pl.struct("start_tick", "entity_id", "entity_serial").rank("dense"),
        player_id=player_id_expr("thrower_steamid", "thrower_name"),
        side=side_expr("thrower_side"),
        type=pl.col("type").replace("flashbang", "flash"),
    )
    every = max(1, round(demo.tick_rate / TRAJECTORY_POINTS_PER_SECOND))
    return _shape(thin_trajectories(assign_round(frame, rounds), every), model.TRAJECTORIES)


def _effects(demo: Demo, rounds: pl.DataFrame, trajectories: pl.DataFrame) -> pl.DataFrame:
    lasting = [
        frame.with_columns(
            type=pl.lit(kind),
            tick=pl.col("start_tick"),
            player_id=player_id_expr("thrower_steamid", "thrower_name"),
            side=side_expr("thrower_side"),
        )
        for kind, frame in (("smoke", demo.smokes), ("molotov", demo.fires))
    ]
    parts = [_shape(assign_round(frame, rounds), model.EFFECTS) for frame in lasting]
    # HE y flash estallan donde acaba su recorrido.
    instant = (
        trajectories.filter(pl.col("type").is_in(["he", "flash"]))
        .sort("tick")
        .group_by("grenade", maintain_order=True)
        .last()
        .with_columns(end_tick="tick")
    )
    return pl.concat([*parts, _shape(instant, model.EFFECTS)]).sort("tick", "type")


def _positions(demo: Demo, rounds: pl.DataFrame, tick_rate: float) -> pl.DataFrame:
    snapshots = demo.snapshots(
        every=max(1, round(tick_rate / SAMPLES_PER_SECOND)),
        start_tick=rounds["freeze_end_tick"].min(),
        end_tick=rounds["close_tick"].max(),
    )
    frame = snapshots.select(
        "tick",
        "name",
        "x",
        "y",
        "z",
        "yaw",
        "pitch",
        "health",
        "has_bomb",
        "money",
        player_id=player_id_expr("steamid", "name"),
        side=side_expr("side"),
        weapon="active_weapon",
        crouched="is_crouched",
    ).filter(pl.col("side").is_not_null() & pl.col("player_id").is_not_null())
    return assign_round(frame, rounds)


def _round_players(demo: Demo, rounds: pl.DataFrame, positions: pl.DataFrame) -> pl.DataFrame:
    """Quién jugó cada ronda: quien estuvo vivo en algún momento antes de que se decidiera."""
    played = (
        positions.join(rounds.select("round", "end_tick"), on="round")
        .filter((pl.col("health") > 0) & (pl.col("tick") <= pl.col("end_tick")))
        .sort("tick")
        .group_by("round", "player_id", maintain_order=True)
        .agg(pl.col("name").last(), pl.col("side").first())
    )
    economy = (
        demo.snapshots(ticks=rounds["freeze_end_tick"].to_list())
        .with_columns(player_id=player_id_expr("steamid", "name"))
        .join(rounds.select("round", tick="freeze_end_tick"), on="tick")
        .select("round", "player_id", "equipment_value", "money")
        .unique(["round", "player_id"], keep="first")
    )
    # Se puede seguir comprando unos segundos después de que acabe la congelación.
    buying = positions.join(rounds.select("round", "freeze_end_tick"), on="round").filter(
        pl.col("tick") - pl.col("freeze_end_tick") <= LATE_BUY_SECONDS * demo.tick_rate
    )
    late = late_purchases(buying, _actors(demo.kills), round(demo.tick_rate / 4))
    spent = pl.col("spent").fill_null(0)
    return (
        played.join(economy, on=["round", "player_id"], how="left")
        .join(late, on=["round", "player_id"], how="left")
        .with_columns(pl.col("equipment_value") + spent, (pl.col("money") - spent).clip(0))
        .drop("spent")
    )


def _with_teams(rounds: pl.DataFrame, players: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    rosters: dict[int, dict[str, str]] = {number: {} for number in rounds["round"]}
    for number, player, side in players.select("round", "player_id", "side").iter_rows():
        rosters[number][player] = side
    ct_team = assign_teams(rosters)
    rounds = rounds.with_columns(ct_team=pl.Series([ct_team[n] for n in rounds["round"]], dtype=pl.String))
    t_team = pl.when(pl.col("ct_team") == "A").then(pl.lit("B")).otherwise(pl.lit("A"))
    rounds = rounds.with_columns(
        winner_team=pl.when(pl.col("winner") == "CT").then(pl.col("ct_team")).otherwise(t_team)
    )
    players = players.join(rounds.select("round", "ct_team"), on="round").with_columns(
        team=pl.when(pl.col("side") == "CT").then(pl.col("ct_team")).otherwise(t_team)
    )
    return _shape(rounds, model.ROUNDS), _shape(players, model.ROUND_PLAYERS).sort("round", "side", "name")


def read_game_counters(path: str | Path) -> pl.DataFrame:
    """Contadores internos del propio juego al acabar la partida, solo para validar.

    Lee todos los ticks y llega a unos 850 MB de RAM: no se usa en el análisis normal.
    """
    demo = Demo(str(path))
    last = clean_rounds(demo.rounds).sort("round").row(-1, named=True)
    end, limit = last["end_tick"], last["end_tick"] + 60
    # Tras una rendición no hay final normal: el daño de la última ronda se suma al empezar la siguiente.
    if demo.rounds["start_tick"].max() > end:
        end = limit = last["close_tick"]
    fields = {
        "kills": "m_iKills",
        "deaths": "m_iDeaths",
        "assists": "m_iAssists",
        "damage": "m_iDamage",
        "headshots": "m_iHeadShotKills",
        "utility_damage": "m_iUtilityDamage",
        "enemies_flashed": "m_iEnemiesFlashed",
    }
    return (
        demo.ticks(["name", *(_STATS + field for field in fields.values())])
        # El juego suma el daño al cerrar la ronda; más tarde añade las desconexiones.
        # De quien se fue antes queda lo último que marcaba.
        .filter(pl.col("tick") <= limit)
        .sort("tick")
        .group_by("steamid")
        .agg(
            pl.col("name").last(),
            *(pl.col(_STATS + f).drop_nulls().last().alias(k) for k, f in fields.items()),
            left=pl.col("tick").last() < end,
        )
        # A quien se va, el juego le suma el daño de su última ronda cuando awpy ya no lo lee.
        .with_columns(pl.when(~pl.col("left")).then(pl.col("damage", "utility_damage")))
        .drop("left")
        .select(pl.col("steamid").cast(pl.String).alias("player_id"), pl.exclude("steamid"))
    )
