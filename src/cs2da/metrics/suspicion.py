"""Índice de sospecha: cuánto se sale un jugador de lo normal. No es una probabilidad ni una prueba.

Cada señal compara al jugador con lo observado en 100 actuaciones de 10 partidas reales. Se puntúa el extremo
prudente de su intervalo, no el valor medido, para que una muestra pequeña no dispare el índice.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, sqrt

import polars as pl

from ..maps.sight import Sight
from ..parser.model import UNITS_TO_METERS, ParsedMatch

LOW_REACTION_MS = 280  # por debajo, la reacción se marca como sospechosa
FAST_MS = 200  # reacción suelta que merece verse

_Z = 1.28  # intervalo prudente: 90 % por un lado
_FOV = 50  # grados desde el centro de la pantalla
_HIDDEN_SECONDS = 0.25  # menos tiempo oculto no cuenta como volver a aparecer
_SNAP_FROM, _SNAP_TO, _SNAP_TICKS = 6.0, 1.5, 2
_SNAP_SECONDS = 0.25  # antes del disparo
_TRACK_DEGREES, _TRACK_TURN, _TRACK_SECONDS, _FORGET_SECONDS = 3.0, 10.0, 0.75, 2.0
_TRACK_METERS = (4, 60)
_SMOKE_RADIUS = 130
_SPRAY = 7  # balas de una ráfaga que se comparan
_SPRAY_WEAPONS = ("ak47", "m4a1", "m4a1_silencer", "galilar", "famas")
_NO_GUN = ("knife", "bayonet", "inferno", "molotov", "incgrenade", "hegrenade", "flashbang", "smokegrenade",
           "decoy", "world", "planted_c4", "c4", "taser")  # fmt: skip
_SNIPERS = ("awp", "ssg08", "scar20", "g3sg1")
_EYES = ("eye_x", "eye_y", "eye_z")


@dataclass(frozen=True)
class Signal:
    weight: float  # lo máximo que puede aportar por sí sola
    start: float  # desde aquí empieza a sumar
    full: float  # aquí suma todo su peso
    least: int  # muestra mínima


SIGNALS = {
    "snap": Signal(0.7, 0.03, 0.20, 10),
    "reaction": Signal(0.6, 330, 200, 8),
    "tracking": Signal(0.6, 0.15, 0.80, 5),
    "recoil": Signal(0.4, 1.0, 0.4, 6),
    "blind_kills": Signal(0.35, 0.25, 0.60, 8),
    "headshots": Signal(0.15, 0.75, 0.95, 10),
}


def analyse(match: ParsedMatch, positions: pl.DataFrame, aim: pl.DataFrame, sight: Sight | None) -> list[dict]:
    """Índice, señales y momentos de cada jugador. Sin ``sight`` faltan la reacción y el seguimiento."""
    found = {rule: {} for rule in SIGNALS}
    moments: list[dict] = []
    smokes = match.effects.filter(type="smoke")
    encounters = _encounters(aim, sight, smokes, match.info.tick_rate)
    _aiming(encounters, found, moments, with_sight=sight is not None)
    if sight:
        _tracking(match, positions, sight, smokes, found, moments)
    _recoil(match, found)
    _kills(match, found, moments)

    names = match.names()
    begins = dict(match.rounds.select("round", "freeze_end_tick").iter_rows())
    by_player: dict[str, list[dict]] = {player: [] for player in names}
    for moment in sorted(moments, key=lambda m: m["tick"]):
        player, rival = moment.pop("player_id"), moment.pop("rival_id")
        second = (moment["tick"] - begins[moment["round"]]) / match.info.tick_rate
        if player in by_player:
            by_player[player].append(moment | {"second": second, "rival": names.get(rival)})
    count = {player: 0 for player in names}
    for encounter in encounters:
        count[encounter["player_id"]] = count.get(encounter["player_id"], 0) + 1
    return [
        _verdict({rule: found[rule].get(player) for rule in SIGNALS}, count[player], sight is not None)
        | {"player_id": player, "encounters": count[player], "moments": by_player[player]}
        for player in names
    ]


def _verdict(measures: dict[str, dict | None], encounters: int, complete: bool) -> dict:
    signals, innocent, usable = [], 1.0, 0
    for rule, signal in SIGNALS.items():
        measure = measures[rule]
        if measure is None:
            continue
        enough = measure["samples"] >= signal.least
        points = signal.weight * _ramp(measure["cautious"], signal.start, signal.full) if enough else 0.0
        usable += enough
        innocent *= 1 - points
        signals.append(
            {"rule": rule, "value": measure["value"], "samples": measure["samples"], "enough": enough,
             "points": round(100 * points)}
        )  # fmt: skip
    reaction = measures["reaction"]
    level = None
    if reaction and reaction["samples"] >= SIGNALS["reaction"].least:
        level = "low" if reaction["value"] < LOW_REACTION_MS else "normal"
    enough = encounters >= SIGNALS["snap"].least and usable >= 2
    return {
        "score": round(100 * (1 - innocent)) if enough else None,
        # Una sola partida nunca da una confianza alta.
        "confidence": None if not enough else "medium" if complete and encounters >= 20 else "low",
        "reaction": reaction and {"ms": reaction["value"], "samples": reaction["samples"], "level": level},
        "signals": signals,
    }


def _ramp(value: float, start: float, full: float) -> float:
    return min(1.0, max(0.0, (value - start) / (full - start)))


def _rate(cases: int, total: int) -> dict:
    """Proporción y su límite inferior de Wilson."""
    p, z2 = cases / total, _Z * _Z
    low = (p + z2 / (2 * total) - _Z * sqrt(p * (1 - p) / total + z2 / (4 * total * total))) / (1 + z2 / total)
    return {"value": 100 * p, "cautious": low, "samples": total}


def _median(values: list[float]) -> dict:
    """Mediana y su límite superior: en estas señales, lo sospechoso es que sea baja."""
    ordered, n = sorted(values), len(values)
    high = ordered[min(n, ceil(n / 2 + _Z * sqrt(n) / 2)) - 1]
    return {"value": pl.Series(ordered).median(), "cautious": high, "samples": n}


# --- geometría ---


def _eyes(prefix: str = "") -> list[pl.Expr]:
    height = pl.when(f"{prefix}crouched").then(46.0).otherwise(64.0)
    return [pl.col(f"{prefix}x").alias("eye_x"), pl.col(f"{prefix}y").alias("eye_y"),
            (pl.col(f"{prefix}z") + height).alias("eye_z")]  # fmt: skip


_HEAD = pl.when("victim_crouched").then(44.0).otherwise(62.0)
_CHEST = pl.when("victim_crouched").then(34.0).otherwise(50.0)
_DX, _DY = pl.col("victim_x") - pl.col("eye_x"), pl.col("victim_y") - pl.col("eye_y")
_FLAT = (_DX * _DX + _DY * _DY).sqrt().clip(1.0)


def _wrap(degrees: pl.Expr) -> pl.Expr:
    return (degrees + 180) % 360 - 180


def _miss(height: pl.Expr) -> pl.Expr:
    """Grados entre la mirada y un punto del cuerpo del rival."""
    yaw = _wrap(pl.arctan2(_DY, _DX).degrees() - pl.col("yaw")) * pl.col("pitch").radians().cos()
    pitch = -pl.arctan2(pl.col("victim_z") + height - pl.col("eye_z"), _FLAT).degrees() - pl.col("pitch")
    return (yaw * yaw + pitch * pitch).sqrt()


def _with_miss(frame: pl.DataFrame) -> pl.DataFrame:
    return frame.with_columns(miss=pl.min_horizontal(_miss(_HEAD), _miss(_CHEST)))


def _with_seen(frame: pl.DataFrame, sight: Sight, smokes: pl.DataFrame, tick_rate: float) -> pl.DataFrame:
    """Si hay línea libre a la cabeza, el pecho o un hombro, sin pared ni humo por medio."""
    if frame.is_empty():
        return frame.with_columns(seen=pl.lit(False))
    clear = pl.repeat(False, frame.height, eager=True)
    start = frame.select(_EYES)
    for side, height in ((0, _HEAD), (0, _CHEST), (14, _CHEST), (-14, _CHEST)):
        end = frame.select(
            x=pl.col("victim_x") - _DY / _FLAT * side,
            y=pl.col("victim_y") + _DX / _FLAT * side,
            z=pl.col("victim_z") + height,
        )
        clear = clear | sight(start, end)
    frame = frame.with_row_index("row").with_columns(clear=clear)
    return frame.with_columns(seen=pl.col("clear") & ~pl.col("row").is_in(_smoked(frame, smokes, tick_rate)))


def _smoked(frame: pl.DataFrame, smokes: pl.DataFrame, tick_rate: float) -> list[int]:
    """Filas cuya línea de visión atraviesa un humo ya formado. Se aproxima con una esfera."""
    clouds = smokes.select(
        "round", "end_tick", from_tick=pl.col("tick") + tick_rate / 2, cx="x", cy="y", cz=pl.col("z") + 60
    )
    joined = frame.filter("clear").join(clouds, on="round")
    joined = joined.filter(pl.col("tick").is_between(pl.col("from_tick"), pl.col("end_tick") - tick_rate))
    ray = [_DX, _DY, pl.col("victim_z") + _CHEST - pl.col("eye_z")]
    centre = [pl.col(c) - pl.col(e) for c, e in zip(("cx", "cy", "cz"), _EYES, strict=True)]
    along = (pl.sum_horizontal(r * c for r, c in zip(ray, centre, strict=True))
             / pl.sum_horizontal(r * r for r in ray)).clip(0, 1)  # fmt: skip
    distance = pl.sum_horizontal((r * along - c) ** 2 for r, c in zip(ray, centre, strict=True)).sqrt()
    return joined.filter(distance < _SMOKE_RADIUS)["row"].unique().to_list()


# --- señales ---


def _encounters(aim: pl.DataFrame, sight: Sight | None, smokes: pl.DataFrame, tick_rate: float) -> list[dict]:
    """Una fila por enfrentamiento, con el giro final y, si se puede medir, la reacción en milisegundos."""
    frame = _with_miss(aim.with_columns(_eyes()))
    if sight:
        frame = _with_seen(frame, sight, smokes, tick_rate)
    else:
        frame = frame.with_columns(seen=pl.lit(False))
    grouped = (
        frame.with_columns(seen=pl.col("seen") & (pl.col("miss") < _FOV))
        .sort("encounter", "tick")
        .group_by("encounter", maintain_order=True)
        .agg(pl.col("round", "shot_tick", "player_id", "victim_id").first(), "miss", "seen")
    )
    hidden = round(_HIDDEN_SECONDS * tick_rate)
    last = round(_SNAP_SECONDS * tick_rate)
    rows = []
    for row in grouped.iter_rows(named=True):
        ticks = _ticks_since_seen(row.pop("seen"), hidden)
        rows.append(
            row
            | {
                "snap": _snap(row["miss"][-last - _SNAP_TICKS :]),
                "ms": None if ticks is None else 1000 * ticks / tick_rate,
            }
        )
    return rows


def _ticks_since_seen(seen: list[bool], hidden: int) -> int | None:
    """Ticks entre que el rival aparece y el disparo.

    Es None si al disparar no se veía o si ya se veía desde el principio: ahí no hay reacción que medir.
    """
    if not seen or not seen[-1]:
        return None
    appeared, gap = len(seen) - 1, 0
    for i in range(len(seen) - 1, -1, -1):
        gap = 0 if seen[i] else gap + 1
        if seen[i]:
            appeared = i
        elif gap == hidden:
            return len(seen) - 1 - appeared
    return None


def _snap(miss: list[float]) -> bool:
    """La mira pasa de lejos a clavada en el rival en dos ticks (31 ms), sin frenar antes."""
    return any(
        before - now >= _SNAP_FROM and now <= _SNAP_TO for before, now in zip(miss, miss[_SNAP_TICKS:], strict=False)
    )


def _aiming(encounters: list[dict], found: dict, moments: list[dict], *, with_sight: bool) -> None:
    by_player: dict[str, list[dict]] = {}
    for row in encounters:
        by_player.setdefault(row["player_id"], []).append(row)
        base = {"round": row["round"], "tick": row["shot_tick"], "player_id": row["player_id"],
                "rival_id": row["victim_id"]}  # fmt: skip
        if row["snap"]:
            moments.append(base | {"rule": "snap", "value": None})
        if row["ms"] is not None and row["ms"] < FAST_MS:
            moments.append(base | {"rule": "reaction", "value": row["ms"]})
    for player, rows in by_player.items():
        found["snap"][player] = _rate(sum(r["snap"] for r in rows), len(rows))
        reactions = [r["ms"] for r in rows if r["ms"] is not None]
        if with_sight and reactions:
            found["reaction"][player] = _median(reactions)


def _tracking(
    match: ParsedMatch, positions: pl.DataFrame, sight: Sight, smokes: pl.DataFrame, found: dict, moments: list[dict]
) -> None:
    """Veces que la mira sigue a un rival en movimiento que está tras una pared y no se ha visto hace poco."""
    live = positions.join(match.rounds.select("round", "freeze_end_tick", "end_tick"), on="round").filter(
        (pl.col("health") > 0) & pl.col("tick").is_between(pl.col("freeze_end_tick"), pl.col("end_tick"))
    )
    if live.is_empty():
        return
    victims = live.select(
        "tick", victim_id="player_id", victim_side="side", victim_x="x", victim_y="y", victim_z="z",
        victim_crouched="crouched",
    )  # fmt: skip
    pairs = (
        live.select("round", "tick", "player_id", "side", "yaw", "pitch", *_eyes())
        .join(victims, on="tick")
        .filter(pl.col("side") != pl.col("victim_side"))
    )
    rate = match.info.tick_rate
    pair = ["player_id", "victim_id", "round"]
    pairs = _with_seen(_with_miss(pairs), sight, smokes, rate).sort(*pair, "tick")
    since = pl.col("tick") - pl.when("seen").then("tick").forward_fill().over(pair)
    pairs = pairs.with_columns(
        on=(pl.col("miss") < _TRACK_DEGREES)
        & ~pl.col("seen")
        & (_FLAT * UNITS_TO_METERS).is_between(*_TRACK_METERS)
        & (since.is_null() | (since > _FORGET_SECONDS * rate)),
        bearing=pl.arctan2(_DY, _DX).degrees(),
    )
    turned = _wrap(pl.col("bearing") - pl.col("bearing").first())
    episodes = (
        pairs.with_columns(run=pl.col("on").rle_id().over(pair))
        .filter("on")
        .group_by(*pair, "run")
        .agg(
            tick=pl.col("tick").min(),
            seconds=(pl.col("tick").max() - pl.col("tick").min()) / rate,
            turn=turned.max() - turned.min(),
        )
        # Si el rival no cruza la vista, tener la mira en su sitio es solo vigilar un ángulo.
        .filter((pl.col("seconds") >= _TRACK_SECONDS) & (pl.col("turn") >= _TRACK_TURN))
    )
    per_second = rate / live["tick"].unique().sort().diff().drop_nulls().min() if live["tick"].n_unique() > 1 else 8
    minutes = dict(live.group_by("player_id").agg(pl.len() / per_second / 60).iter_rows())
    cases = dict(episodes.group_by("player_id").len().iter_rows())
    for player, alive in minutes.items():
        n = cases.get(player, 0)
        found["tracking"][player] = {
            "value": n / alive, "cautious": max(0.0, n - _Z * sqrt(n)) / alive, "samples": int(alive)
        }  # fmt: skip
    for row in episodes.iter_rows(named=True):
        moments.append({"rule": "tracking", "round": row["round"], "tick": row["tick"], "value": row["seconds"],
                        "player_id": row["player_id"], "rival_id": row["victim_id"]})  # fmt: skip


def _recoil(match: ParsedMatch, found: dict) -> None:
    """Cuánto cambia el recorrido de la mira entre las ráfagas de un jugador con la misma arma, en grados."""
    gun = ["player_id", "weapon"]
    spray = [*gun, "spray"]
    shots = match.shots.filter(pl.col("weapon").is_in(_SPRAY_WEAPONS)).sort(*gun, "tick")
    shots = shots.with_columns(
        spray=(pl.col("tick").diff().over(gun).fill_null(1_000_000) > 0.15 * match.info.tick_rate).cum_sum().over(gun)
    ).with_columns(bullet=pl.int_range(pl.len()).over(spray), bullets=pl.len().over(spray))
    shots = shots.filter((pl.col("bullets") >= _SPRAY) & (pl.col("bullet") < _SPRAY)).with_columns(
        yaw=_wrap(pl.col("yaw") - pl.col("yaw").first().over(spray)),
        pitch=pl.col("pitch") - pl.col("pitch").first().over(spray),
        sprays=pl.col("spray").n_unique().over(gun),
    )
    # Con pocas ráfagas, su media se parece demasiado a cada una.
    shots = shots.filter((pl.col("sprays") >= 4) & (pl.col("bullet") > 0))
    away = [(pl.col(a) - pl.col(a).mean().over(*gun, "bullet")) ** 2 for a in ("yaw", "pitch")]
    fix = pl.col("sprays").first() / (pl.col("sprays").first() - 1)
    spread = shots.with_columns(away=away[0] + away[1]).group_by(spray).agg((pl.col("away").mean() * fix).sqrt())
    for player, values in spread.group_by("player_id").agg("away").iter_rows():
        found["recoil"][player] = _median(values)


def _kills(match: ParsedMatch, found: dict, moments: list[dict]) -> None:
    kills = match.kills.filter(
        (pl.col("attacker_side") != pl.col("victim_side"))
        & ~pl.col("weapon").is_in(_NO_GUN)
        & ~pl.col("weapon").str.contains("knife")
    ).with_row_index("kill")
    blinds = match.blinds.select("round", "duration", attacker_id="victim_id", from_tick="tick")
    # La ceguera se va aclarando: solo cuenta la primera mitad.
    dark = kills.join(blinds, on=["round", "attacker_id"]).filter(
        pl.col("tick").is_between(
            pl.col("from_tick"), pl.col("from_tick") + pl.col("duration") * match.info.tick_rate / 2
        )
    )["kill"]
    kills = kills.with_columns(
        rule=pl.when(pl.col("kill").is_in(dark.to_list())).then(pl.lit("blind_kill"))
        .when("through_smoke").then(pl.lit("smoke_kill"))
        .when(pl.col("penetrated") > 0).then(pl.lit("wall_kill"))
    )  # fmt: skip
    for player, odd, total in (
        kills.group_by("attacker_id").agg(odd=pl.col("rule").is_not_null().sum(), total=pl.len()).iter_rows()
    ):
        found["blind_kills"][player] = _rate(odd, total)
    for row in kills.filter(pl.col("rule").is_not_null()).iter_rows(named=True):
        moments.append({"rule": row["rule"], "round": row["round"], "tick": row["tick"], "value": None,
                        "player_id": row["attacker_id"], "rival_id": row["victim_id"]})  # fmt: skip
    aimed = kills.filter(~pl.col("weapon").is_in(_SNIPERS)).group_by("attacker_id")
    for player, heads, total in aimed.agg(heads=pl.col("headshot").sum(), total=pl.len()).iter_rows():
        found["headshots"][player] = _rate(heads, total)
