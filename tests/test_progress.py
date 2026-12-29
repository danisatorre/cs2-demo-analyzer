import polars as pl
import pytest
from builders import hit, make_match

from cs2da.metrics import player_rounds, progress


def played(number, map_name, result, *, rounds=1, damage=0):
    """Una partida de la lista y las métricas por ronda de t1 en ella."""
    match = make_match(winners=("T",) * rounds, damages=[hit(1, "t1", "c1", damage)])
    frame = player_rounds(match).filter(player_id="t1").with_columns(match_id=pl.lit(number, pl.Int64))
    return {"id": number, "map_name": map_name, "result": result, "played_at": f"2026-01-{number:02}"}, frame


def data(*games):
    return pl.concat([frame for _, frame in games]), [match for match, _ in games]


def test_maps_add_rounds_instead_of_averaging_matches():
    rounds, matches = data(
        played(1, "de_a", "win", rounds=1, damage=100), played(2, "de_a", "loss", rounds=3), played(3, "de_b", "draw")
    )
    first, second = progress.by_map(rounds, matches)
    assert (first["map_name"], first["matches"], first["wins"], first["losses"]) == ("de_a", 2, 1, 1)
    assert first["adr"] == 25  # 100 en 4 rondas, no la media de 100 y 0
    assert (second["map_name"], second["wins"], second["losses"]) == ("de_b", 0, 0)


@pytest.mark.parametrize(("total", "recent"), [(3, None), (4, 2), (9, 4), (12, 5)])
def test_recent_matches_against_the_previous_ones(total, recent):
    # Desordenadas a propósito: manda la fecha.
    rounds, matches = data(*(played(n, "de_a", "win", damage=n) for n in reversed(range(1, total + 1))))
    periods = progress.by_period(rounds, matches)
    if recent is None:
        assert periods is None
        return
    assert (periods["recent"]["matches"], periods["before"]["matches"]) == (recent, total - recent)
    assert periods["recent"]["damage"] == sum(range(total - recent + 1, total + 1))
