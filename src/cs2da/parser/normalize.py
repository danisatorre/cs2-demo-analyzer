"""Limpieza de los datos en bruto. Funciones puras, sin awpy, para poder probarlas."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

import polars as pl

SIDES = {"terrorist": "T", "counter-terrorist": "CT"}
_MATCH_ID = re.compile(r"match730_(\d{21})_")
_CS2_LAUNCH = datetime(2023, 3, 1, tzinfo=UTC)


def side_expr(column: str) -> pl.Expr:
    """Bando corto; espectadores y desconocidos pasan a null."""
    return pl.col(column).cast(pl.String).replace_strict(SIDES, default=None, return_dtype=pl.String)


def player_id_expr(steamid: str, name: str) -> pl.Expr:
    """SteamID64 como texto. Los bots no tienen SteamID, así que se identifican por nombre."""
    return (
        pl.when(pl.col(steamid) > 0)
        .then(pl.col(steamid).cast(pl.String))
        .when(pl.col(name).is_not_null())
        .then(pl.lit("BOT:") + pl.col(name))
        .otherwise(None)
    )


def clean_rounds(raw: pl.DataFrame) -> pl.DataFrame:
    """Quita rondas de cuchillo, incompletas y reiniciadas, y renumera desde 1.

    Si el contador de rondas retrocede (reinicio o copia de seguridad), solo valen las
    rondas jugadas después: las anteriores con ese número o mayor se descartan.
    """
    kept: list[dict] = []
    for row in raw.sort("end_tick").iter_rows(named=True):
        while kept and kept[-1]["round_num"] >= row["round_num"]:
            kept.pop()
        kept.append(row)
    kept = [
        r for r in kept if not r["is_knife_round"] and r["winner_side"] in SIDES and r["freeze_end_tick"] is not None
    ]
    return pl.DataFrame(
        [
            {
                "round": number,
                "start_tick": r["start_tick"] if r["start_tick"] is not None else r["freeze_end_tick"],
                "freeze_end_tick": r["freeze_end_tick"],
                "end_tick": r["end_tick"],
                "close_tick": max(r["official_end_tick"] or 0, r["end_tick"]),
                "winner": SIDES[r["winner_side"]],
                "reason": r["reason_name"],
            }
            for number, r in enumerate(kept, 1)
        ],
        schema={
            "round": pl.Int32,
            "start_tick": pl.Int32,
            "freeze_end_tick": pl.Int32,
            "end_tick": pl.Int32,
            "close_tick": pl.Int32,
            "winner": pl.String,
            "reason": pl.String,
        },
    )


def assign_round(events: pl.DataFrame, rounds: pl.DataFrame) -> pl.DataFrame:
    """Añade ``round`` y descarta lo que ocurre fuera de juego.

    Una ronda va del fin del tiempo de compra hasta que empieza la siguiente. Quedan fuera el
    calentamiento, las rondas descartadas, el tiempo de compra y lo posterior a la partida.
    """
    windows = rounds.select("round", _from="freeze_end_tick", _to="close_tick").sort("_from")
    return (
        events.with_columns(pl.col("tick").cast(pl.Int32))
        .sort("tick", maintain_order=True)
        .join_asof(windows, left_on="tick", right_on="_from", strategy="backward")
        # El tick de cierre ya es de la ronda siguiente, salvo en la última.
        .filter((pl.col("tick") < pl.col("_to")) | (pl.col("tick") == rounds["end_tick"].max()))
        .drop("_from", "_to", strict=False)
    )


def assign_teams(rosters: dict[int, dict[str, str]]) -> dict[int, str]:
    """Qué equipo (A o B) juega de CT en cada ronda.

    ``rosters`` es ``{ronda: {jugador: bando}}``. Se sigue a los jugadores en vez de contar
    rondas, y así funciona con cualquier formato, prórrogas incluidas. A empieza de CT.
    """
    team_of: dict[str, str] = {}
    result: dict[int, str] = {}
    ct_team = "A"
    for number in sorted(rosters):
        votes = {"A": 0, "B": 0}
        for player, side in rosters[number].items():
            if player in team_of:
                team = team_of[player]
                votes[team if side == "CT" else _other(team)] += 1
        if votes["A"] != votes["B"]:
            ct_team = max(votes, key=votes.__getitem__)
        for player, side in rosters[number].items():
            team_of[player] = ct_team if side == "CT" else _other(ct_team)
        result[number] = ct_team
    return result


def _other(team: str) -> str:
    return "B" if team == "A" else "A"


def player_slots(frame: pl.DataFrame, events: pl.DataFrame) -> pl.DataFrame:
    """Jugador que ocupa cada puesto del servidor (``slot``), deducido de los eventos ya resueltos.

    Si un puesto ha tenido más de un ocupante no se puede saber cuál era, y se descarta.
    """
    if frame.height != events.height:
        return pl.DataFrame(schema={"slot": pl.String, "steamid": pl.UInt64, "name": pl.String})
    known = pl.concat(
        pl.DataFrame({"slot": events[slot], "steamid": frame[f"{who}_steamid"], "name": frame[f"{who}_name"]})
        for who, slot in (("attacker", "attacker"), ("victim", "userid"))
    ).drop_nulls()
    return (
        known.group_by("slot")
        .agg(pl.col("steamid").first(), pl.col("name").last(), n=pl.struct("steamid", "name").n_unique())
        .filter(pl.col("n") == 1)
        .drop("n")
    )


def fill_authors(frame: pl.DataFrame, events: pl.DataFrame, slots: pl.DataFrame) -> pl.DataFrame:
    """Recupera el autor de los impactos que lo han perdido. ``events`` lleva las mismas filas que ``frame``."""
    if frame.height != events.height or frame["tick"].to_list() != events["tick"].to_list():
        return frame
    return (
        frame.with_columns(slot=events["attacker"])
        .join(slots, on="slot", how="left", maintain_order="left")
        .with_columns(
            pl.when(pl.col("attacker_name").is_null())
            .then(pl.col(column))
            .otherwise(pl.col(f"attacker_{column}"))
            .alias(f"attacker_{column}")
            for column in ("steamid", "name")
        )
        .drop("slot", "steamid", "name")
    )


def fill_sides(events: pl.DataFrame, players: pl.DataFrame) -> pl.DataFrame:
    """Bando de los autores recuperados: el que tenían en esa ronda."""
    sides = players.select("round", attacker_id="player_id", _side="side")
    return (
        events.join(sides, on=["round", "attacker_id"], how="left", maintain_order="left")
        .with_columns(attacker_side=pl.coalesce("attacker_side", "_side"))
        .drop("_side")
    )


def thin_trajectories(points: pl.DataFrame, every: int) -> pl.DataFrame:
    """Deja un punto cada ``every`` ticks y siempre el primero y el último de cada granada.

    Una granada pertenece entera a la ronda en que se lanzó.
    """
    tick = pl.col("tick")
    return (
        points.sort("grenade", "tick")
        .with_columns(
            pl.col("round").first().over("grenade"),
            _first=tick.min().over("grenade"),
            _last=tick.max().over("grenade"),
        )
        .filter(((tick - pl.col("_first")) % every == 0) | (tick == pl.col("_last")))
        .drop("_first", "_last")
    )


def released(throws: pl.DataFrame, flights: pl.DataFrame, delay: int) -> pl.DataFrame:
    """Quita los lanzamientos cuya granada no llegó a salir porque el jugador murió en ese instante.

    ``flights`` lleva el inicio (``start_tick``) de cada granada, unos ticks después de lanzarla.
    """
    keys = ["player_id", "type"]
    starts = flights.select(*keys, pl.col("start_tick").cast(pl.Int64)).unique().sort("start_tick")
    return (
        throws.with_columns(_tick=pl.col("tick").cast(pl.Int64))
        .sort("_tick")
        .join_asof(
            starts,
            left_on="_tick",
            right_on="start_tick",
            by=keys,
            strategy="forward",
            tolerance=delay,
            coalesce=False,
            check_sortedness=False,
        )
        .filter(pl.col("start_tick").is_not_null())
        .drop("_tick", "start_tick")
    )


def hostage_events(carried: pl.DataFrame, rescues: list[int], delay: int) -> pl.DataFrame:
    """Cuándo recoge, suelta o rescata un rehén cada jugador.

    ``carried`` dice qué rehén (``hostage``) lleva cada jugador en cada tick, o null si ninguno.
    Al morir o acabar la ronda el juego puede dejar el último valor: ahí no hay evento.
    """
    previous = pl.col("hostage").shift(1).over("player_id")
    rescued = pl.any_horizontal(pl.lit(False), *((pl.col("tick") - tick).abs() <= delay for tick in rescues))
    return (
        carried.sort("tick")
        .with_columns(_previous=previous)
        .filter(pl.col("hostage").ne_missing(pl.col("_previous")))
        .with_columns(
            event=pl.when(pl.col("hostage").is_not_null())
            .then(pl.lit("hostage_pickup"))
            .when(rescued)
            .then(pl.lit("hostage_rescue"))
            .otherwise(pl.lit("hostage_drop"))
        )
        .drop("_previous")
    )


def late_purchases(samples: pl.DataFrame, kills: pl.DataFrame, reward_delay: int) -> pl.DataFrame:
    """Gasto neto (``spent``) por jugador y ronda en las muestras de dinero dadas.

    Vender lo comprado lo devuelve, así que las subidas también cuentan, salvo si el jugador
    acaba de hacer una kill (``reward_delay`` ticks antes como mucho): eso es la recompensa.
    """
    keys = ["round", "player_id"]
    rewards = kills.select(pl.col("tick").cast(pl.Int32), player_id="attacker_id", _kill="tick").drop_nulls()
    return (
        samples.sort("tick")
        .with_columns(_change=pl.col("money").cast(pl.Int32).diff().over(keys))
        .join_asof(rewards.sort("tick"), on="tick", by="player_id", tolerance=reward_delay, check_sortedness=False)
        .filter((pl.col("_change") < 0) | pl.col("_kill").is_null())
        .group_by(keys)
        .agg(spent=-pl.col("_change").sum())
    )


def cap_damage(hits: pl.DataFrame) -> pl.DataFrame:
    """Añade ``damage``: el daño del impacto limitado a la vida que le quedaba a la víctima."""
    health: dict[tuple, int] = {}
    real: list[int] = []
    for number, victim, raw, after in hits.select("round", "victim_id", "dmg_health", "health_post").iter_rows():
        key = (number, victim)
        real.append(max(0, min(raw, health.get(key, 100))))
        health[key] = after
    return hits.with_columns(pl.Series("damage", real, dtype=pl.Int32))


def estimate_played_at(file_name: str, file_time: datetime) -> tuple[datetime, str]:
    """Fecha de la partida: del ID del nombre oficial de Valve o, si no, la del archivo.

    La relación entre el ID y la fecha (ID / 2^31 = segundos Unix) es una observación, no está
    documentada por Valve. Por eso solo se acepta si es posterior a CS2 y no supera la del archivo.
    """
    found = _MATCH_ID.search(file_name)
    if found:
        date = datetime.fromtimestamp(int(found.group(1)) >> 31, UTC)
        if _CS2_LAUNCH <= date <= file_time + timedelta(days=1):
            return date, "match_id"
    return file_time, "file"


def first_shots(damages: pl.DataFrame, shots: pl.DataFrame, tick_rate: float) -> pl.DataFrame:
    """Primer disparo de la ráfaga con la que cada jugador empieza a acertar a un rival.

    Un enfrentamiento nuevo con el mismo rival exige 3 s sin acertarle. Una ráfaga se corta con 0,4 s sin disparar.
    """
    pair = ["round", "attacker_id", "victim_id"]
    hits = (
        damages.filter(pl.col("attacker_side") != pl.col("victim_side"))
        .sort("tick")
        .with_columns(gap=pl.col("tick").diff().over(pair))
        .filter(pl.col("gap").is_null() | (pl.col("gap") > 3 * tick_rate))
        .select("round", "tick", "weapon", "victim_id", player_id="attacker_id")
    )
    who = ["round", "player_id"]
    bursts = shots.sort("tick").with_columns(
        burst=(pl.col("tick").diff().over(who).fill_null(1_000_000) > 0.4 * tick_rate).cum_sum().over(who)
    )
    bursts = bursts.with_columns(shot_tick=pl.col("tick").min().over(*who, "burst")).select(
        *who, "tick", "shot_tick", fired="weapon"
    )
    # El daño llega en el mismo tick del disparo o en el siguiente.
    return (
        hits.join_asof(bursts, on="tick", by=who, strategy="backward", tolerance=2, check_sortedness=False)
        .filter(pl.col("shot_tick").is_not_null())
        .select("round", "shot_tick", "player_id", "victim_id", weapon="fired")
        .unique(["shot_tick", "player_id", "victim_id"])
        .sort("shot_tick", "player_id", "victim_id")
        .with_columns(encounter=pl.int_range(pl.len(), dtype=pl.Int32))
    )
