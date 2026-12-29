import sqlite3
from dataclasses import replace
from datetime import UTC, datetime

import polars as pl
import pytest
from builders import TEAM_CT, TEAM_T, blind, frame, hit, kill, make_match, throw
from polars.testing import assert_frame_equal

from cs2da.db import NewerDatabaseError, connect, migrate, store
from cs2da.metrics import duels, player_rounds, utility
from cs2da.parser import model
from cs2da.paths import DataPaths


@pytest.fixture
def paths(tmp_path):
    paths = DataPaths(tmp_path / "datos")
    paths.create()
    migrate(paths.database)
    return paths


@pytest.fixture
def db(paths):
    connection = connect(paths.database)
    yield connection
    connection.close()


def sample(sha="a", played_at=datetime(2026, 1, 1, tzinfo=UTC), **kwargs):
    match = make_match(
        winners=("T", "CT", "T"),
        kills=[kill(1, "t1", "c1", headshot=True), kill(2, None, "t2"), kill(9, "c2", "t1", round=2, assister="c3")],
        damages=[hit(1, "t1", "c1", 100), hit(5, "c2", "t1", 40, round=2, weapon="hegrenade")],
        blinds=[blind("t1", "c1", 1.25)],
        throws=[throw("t1", "flash")],
        **kwargs,
    )
    return replace(match, info=replace(match.info, sha256=sha, played_at=played_at))


def test_match_survives_the_round_trip(db, paths):
    match = sample()
    match_id = store.save_match(db, paths, match)
    loaded = store.load_match(db, match_id)
    assert loaded.info == match.info
    assert loaded.score == match.score == {"A": 1, "B": 2}
    for name in ("rounds", "kills", "damages", "blinds", "throws", "bomb"):
        assert_frame_equal(getattr(loaded, name), getattr(match, name))
    assert_frame_equal(loaded.round_players, match.round_players, check_row_order=False)
    assert_frame_equal(duels(loaded, "t1"), duels(match, "t1"))
    assert_frame_equal(utility(loaded), utility(match), check_row_order=False)


def test_grenade_paths_and_effects_survive_the_round_trip(db, paths):
    place = {"player_id": "t1", "side": "T", "type": "he", "x": 1.5, "y": -2.0, "z": 3.0}
    points = [place | {"round": r, "grenade": r, "tick": t} for r, t in ((1, 10), (1, 14), (2, 20))]
    effects = frame([place | {"round": 1, "tick": 14, "end_tick": 14}], model.EFFECTS)
    match = replace(sample(), trajectories=frame(points, model.TRAJECTORIES), effects=effects)
    match_id = store.save_match(db, paths, match)
    assert_frame_equal(store.load_match(db, match_id).effects, effects)
    assert_frame_equal(store.load_trajectories(db, match_id, 1), match.trajectories.head(2))


def test_aim_and_shots_survive_the_round_trip(db, paths):
    aim = frame([{"encounter": 0, "round": 1, "tick": 5, "player_id": "t1", "yaw": 1.5}], model.AIM)
    shot = {"round": 1, "tick": 5, "player_id": "t1", "weapon": "ak47", "yaw": 1.5, "pitch": -2.0}
    match = replace(sample(), aim=aim, shots=frame([shot], model.SHOTS))
    loaded = store.load_match(db, store.save_match(db, paths, match))
    assert_frame_equal(loaded.shots, match.shots)
    assert_frame_equal(store.load_aim(paths, loaded), aim)


def test_stored_metrics_equal_the_calculated_ones(db, paths):
    match = sample()
    match_id = store.save_match(db, paths, match)
    stored = store.load_player_rounds(db, match_id=match_id).drop("match_id")
    assert_frame_equal(stored, player_rounds(match), check_row_order=False)


def test_steamid_is_stored_as_text(db, paths):
    big = "76561190000000001"
    match = sample()
    renamed = match.round_players.with_columns(pl.col("player_id").replace("t1", big))
    store.save_match(db, paths, replace(match, round_players=renamed))
    row = db.execute("SELECT player_id, typeof(player_id) FROM match_players WHERE player_id = ?", (big,)).fetchone()
    assert tuple(row) == (big, "text")


def test_same_demo_is_rejected_and_nothing_is_duplicated(db, paths):
    match_id = store.save_match(db, paths, sample())
    with pytest.raises(store.DuplicateMatchError) as error:
        store.save_match(db, paths, sample())
    assert error.value.match_id == match_id
    assert db.execute("SELECT COUNT(*) FROM kills").fetchone()[0] == 3


def test_outdated_match_is_replaced_keeping_id_and_manual_date(db, paths, monkeypatch):
    match_id = store.save_match(db, paths, sample())
    date = datetime(2025, 5, 5, tzinfo=UTC)
    store.set_played_at(db, match_id, date)
    monkeypatch.setattr(store, "DATA_VERSION", store.DATA_VERSION + 1)
    assert store.get_match(db, match_id)["outdated"]
    assert store.find_current(db, "a") is None
    assert store.save_match(db, paths, sample()) == match_id
    match = store.get_match(db, match_id)
    assert (match["outdated"], match["played_at"], match["played_at_source"]) == (False, date.isoformat(), "manual")
    assert db.execute("SELECT COUNT(*) FROM kills").fetchone()[0] == 3


def test_a_failed_save_leaves_no_trace(db, paths, monkeypatch):
    def fail(*args):
        raise sqlite3.OperationalError("disco lleno")

    monkeypatch.setattr(store, "_insert", fail)
    with pytest.raises(sqlite3.OperationalError):
        store.save_match(db, paths, sample())
    assert db.execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 0
    assert list(paths.positions.iterdir()) == []


def test_delete_removes_events_and_positions_but_not_other_matches(db, paths):
    first, second = store.save_match(db, paths, sample("a")), store.save_match(db, paths, sample("b"))
    assert store.delete_match(db, paths, first)
    assert not store.delete_match(db, paths, first)
    tables = ("rounds", "round_players", "kills", "damages", "blinds", "grenades", "match_players")
    for table in tables:
        assert {r[0] for r in db.execute(f"SELECT match_id FROM {table}")} == {second}, table
    assert {p.name for p in paths.positions.iterdir()} == {"b.parquet", "b.aim.parquet"}


def test_players_use_the_latest_name_and_leave_bots_out(db, paths):
    def named(match, name):
        players = match.round_players.with_columns(
            name=pl.when(pl.col("player_id") == "t1").then(pl.lit(name)).otherwise("name"),
            player_id=pl.col("player_id").replace("c5", "BOT:Leo"),
        )
        return replace(match, round_players=players)

    store.save_match(db, paths, named(sample("new", datetime(2026, 3, 1, tzinfo=UTC)), "Nuevo"))
    store.save_match(db, paths, named(sample("old", datetime(2026, 2, 1, tzinfo=UTC)), "Antiguo"))
    players = {p["player_id"]: p for p in store.list_players(db)}
    assert players["t1"] == {"player_id": "t1", "name": "Nuevo", "matches": 2}
    assert set(players) == set(TEAM_T + TEAM_CT) - {"c5"}


def test_result_depends_on_the_players_team(db, paths):
    match_id = store.save_match(db, paths, sample())
    assert store.get_match(db, match_id, "t1")["result"] == "win"
    assert store.get_match(db, match_id, "c1")["result"] == "loss"
    assert store.get_match(db, match_id, "otro")["result"] is None


def test_migrations_are_applied_once_and_newer_databases_are_refused(tmp_path):
    path = tmp_path / "x.db"
    steps = ["CREATE TABLE a (x);"]
    migrate(path, steps)
    migrate(path, steps)
    migrate(path, [*steps, "CREATE TABLE b (x);"])
    connection = connect(path)
    assert connection.execute("PRAGMA user_version").fetchone()[0] == 2
    with pytest.raises(NewerDatabaseError):
        migrate(path, steps)
    connection.close()


def test_a_broken_migration_is_rolled_back(tmp_path):
    path = tmp_path / "x.db"
    with pytest.raises(sqlite3.Error):
        migrate(path, ["CREATE TABLE a (x); CREATE TABLE a (x);"])
    connection = connect(path)
    assert connection.execute("PRAGMA user_version").fetchone()[0] == 0
    assert connection.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0
    connection.close()
