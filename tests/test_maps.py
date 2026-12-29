import json
import urllib.error

import polars as pl
import pytest
from builders import END, ROUND_TICKS, frame, kill, make_match

from cs2da import maps
from cs2da.maps import Radar
from cs2da.metrics import heatmap
from cs2da.parser import model
from cs2da.paths import DataPaths

FLAT = Radar("de_test", pos_x=-1000, pos_y=2000, scale=2.0, floor=None, images={})
TWO = Radar("de_doble", pos_x=0, pos_y=0, scale=1.0, floor=-495, images={})


def install(paths, version="100", names=("de_test",), complete=True):
    """Simula una descarga terminada de awpy."""
    folder = paths.maps / version
    (folder / "radars").mkdir(parents=True)
    sections = {"default": {"AltitudeMax": "10000", "AltitudeMin": "-495"}, "lower": {}}
    data = {name: {"pos_x": -1000, "pos_y": 2000, "scale": 2, "verticalsections": sections} for name in names}
    (folder / "map_data.json").write_text(json.dumps(data))
    for name in names:
        (folder / "radars" / f"{name}.png").write_bytes(b"png")
    if complete:
        (folder / ".images.zip.done").touch()
    return folder


def project(radar, *points):
    data = pl.DataFrame(points, schema=["x", "y", "z"], orient="row")
    return data.select(radar.project("x", "y", "z")).rows()


def test_corners_and_centre():
    side = 2.0 * 1024
    points = [(-1000, 2000, 0), (-1000 + side, 2000 - side, 0), (-1000 + side / 2, 2000 - side / 2, 0)]
    assert project(FLAT, *points) == [(0, 0, "upper"), (1, 1, "upper"), (0.5, 0.5, "upper")]


def test_levels_split_at_the_floor_height():
    assert [row[2] for row in project(TWO, (0, 0, -494), (0, 0, -495), (0, 0, -496))] == ["upper", "upper", "lower"]
    assert [row[2] for row in project(FLAT, (0, 0, -9000))] == ["upper"]


def test_a_lower_image_is_needed_to_have_two_levels(tmp_path):
    paths = DataPaths(tmp_path)
    folder = install(paths)
    assert maps.find_radar(paths, "de_test").levels == ["upper"]
    (folder / "radars" / "de_test_lower.png").write_bytes(b"png")
    radar = maps.find_radar(paths, "de_test")
    assert (radar.levels, radar.floor) == (["upper", "lower"], -495)


def test_newest_complete_version_wins(tmp_path):
    paths = DataPaths(tmp_path)
    assert maps.find_radar(paths, "de_test") is None
    install(paths, "99")
    install(paths, "100")
    install(paths, "101", complete=False)
    install(paths, "102", names=("de_otro",))
    assert maps.find_radar(paths, "de_test").images["upper"].parts[-3] == "100"
    assert maps.find_radar(paths, "de_nada") is None


def test_download_errors_are_explained(tmp_path, monkeypatch):
    from awpy import data

    def offline():
        raise urllib.error.URLError("sin red")

    monkeypatch.setattr(data, "latest_version", offline)
    with pytest.raises(maps.DownloadError, match="conexión a internet"):
        maps.download(DataPaths(tmp_path), "de_test")


def test_nothing_is_downloaded_when_the_map_is_already_there(tmp_path, monkeypatch):
    from awpy import data

    paths = DataPaths(tmp_path)
    install(paths)
    monkeypatch.setattr(data, "latest_version", lambda: pytest.fail("no debía descargar"))
    assert maps.download(paths, "de_test").map_name == "de_test"


def located(event, attacker=(0, 0, 0), victim=(100, 0, 0)):
    places = {"attacker": attacker, "victim": victim}
    return event | {f"{who}_{axis}": p[i] for who, p in places.items() if p for i, axis in enumerate("xyz")}


def test_events_show_the_player_and_the_rival():
    match = make_match(
        kills=[
            located(kill(64, "t1", "c1", weapon="awp"), attacker=(-1000, 2000, 0), victim=(1048, -48, 0)),
            located(kill(128, "c2", "t1"), attacker=(1048, -48, 0), victim=(-1000, 2000, 0)),
            located(kill(192, "t2", "c3")),
        ]
    )
    kill_row, death_row = heatmap.events(match, "t1", FLAT).to_dicts()
    assert (kill_row["kind"], kill_row["u"], kill_row["rival_u"], kill_row["rival_id"]) == ("kill", 0, 1, "c1")
    assert (kill_row["second"], kill_row["side"], kill_row["weapon"]) == (1, "T", "awp")
    assert (death_row["kind"], death_row["u"], death_row["rival_u"], death_row["rival_id"]) == ("death", 0, 1, "c2")


def test_teamkills_and_falls():
    match = make_match(
        kills=[
            located(kill(1, "t1", "t2")),  # matar a un compañero no es una kill
            located(kill(2, None, "t1", weapon="world"), attacker=None),
            located(kill(3, "t1", "t1", weapon="world")),
        ]
    )
    rows = heatmap.events(match, "t1", FLAT).to_dicts()
    assert [(r["kind"], r["rival_id"], r["rival_u"], r["distance_m"]) for r in rows] == [
        ("death", None, None, None)
    ] * 2


def test_positions_keep_live_time_at_a_constant_rate():
    def at(offset, *, round=1, player="t1", health=100):
        place = {"side": "T", "x": 0.0, "y": 0.0, "z": 0.0, "weapon": "ak47"}
        return place | {"round": round, "tick": round * ROUND_TICKS + offset, "player_id": player, "health": health}

    # Guardadas cada 8 ticks (8 por segundo a 64 ticks/s): quedan 2 por segundo.
    rows = [at(t) for t in range(0, 640, 8)] + [at(640, health=0), at(END + 32), at(0, player="t2")]
    result = heatmap.positions(make_match(), frame(rows, model.POSITIONS), "t1", FLAT)
    assert result.height == 10 * heatmap.POSITIONS_PER_SECOND


def test_player_without_positions():
    assert heatmap.positions(make_match(), frame([], model.POSITIONS), "t1", FLAT).is_empty()
    assert heatmap.events(make_match(), "t1", FLAT).is_empty()


def test_newest_complete_geometry_wins(tmp_path):
    paths = DataPaths(tmp_path)
    assert maps.find_mesh(paths, "de_test") is None
    for version in ("99", "100", "101"):
        folder = paths.maps / version / "geometry"
        folder.mkdir(parents=True)
        (folder / "de_test.mesh").touch()
        if version != "101":
            (folder.parent / ".geometry.zip.done").touch()
    assert maps.find_mesh(paths, "de_test").parts[-3] == "100"
    assert maps.find_mesh(paths, "de_otro") is None
