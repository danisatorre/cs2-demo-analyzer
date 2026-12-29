import time
from pathlib import Path

import pytest
from builders import hit, kill, make_match, throw
from fake_workers import scripted
from fastapi.testclient import TestClient
from test_maps import install

from cs2da.api.app import create_app
from cs2da.db import connect, store
from cs2da.importer import ImportQueue
from cs2da.paths import DataPaths

TOKEN = "secreto"
DEMOS = sorted((Path(__file__).parent.parent / "demos").glob("*.dem"))


def make_client(paths, queue=None, token=TOKEN, base_url="http://127.0.0.1"):
    headers = {"X-Token": token} if token else {}
    return TestClient(create_app(paths, "secreto", queue), base_url=base_url, headers=headers)


@pytest.fixture
def paths(tmp_path):
    paths = DataPaths(tmp_path / "datos")
    paths.create()
    return paths


@pytest.fixture
def client(paths):
    with make_client(paths, ImportQueue(paths, target=scripted)) as client:
        yield client


@pytest.fixture
def match_id(client, paths):
    connection = connect(paths.database)
    match = make_match(
        winners=("T", "CT"),
        kills=[kill(64, "t1", "c1"), kill(128, "c2", "t1", round=2)],
        damages=[hit(64, "t1", "c1", 100)],
        throws=[throw("t1", "smoke")],
    )
    saved = store.save_match(connection, paths, match)
    connection.close()
    return saved


def test_every_route_needs_the_token(paths):
    app = create_app(paths, TOKEN)
    routes = [r for r in app.openapi()["paths"].items()]
    assert len(routes) >= 9
    with TestClient(app, base_url="http://127.0.0.1") as client:
        for path, methods in routes:
            url = (
                path.replace("{match_id}", "1")
                .replace("{job_id}", "1")
                .replace("{map_name}", "de_x")
                .replace("{number}", "1")
            )
            for method in methods:
                assert client.request(method, url).status_code == 401, (method, url)
        assert client.get("/api/matches", headers={"X-Token": "otro"}).status_code == 401
        assert client.get("/api/matches", headers={"X-Token": "ñ".encode()}).status_code == 401


def test_other_hosts_are_refused(paths):
    with make_client(paths, base_url="http://web-maliciosa.example") as client:
        assert client.get("/api/matches").status_code == 400


def test_empty_application(client):
    assert client.get("/api/matches").json() == []
    assert client.get("/api/players").json() == []
    assert client.get("/api/me").json() == {"player_id": None}
    assert client.get("/api/matches/1").status_code == 404
    assert client.get("/api/matches/1/rounds").status_code == 404


def test_choosing_who_i_am_adds_my_stats(client, match_id):
    assert client.get("/api/matches").json()[0]["stats"] is None
    assert client.put("/api/me", json={"player_id": "nadie"}).status_code == 404
    assert client.put("/api/me", json={"player_id": "t1"}).status_code == 200
    assert client.get("/api/me").json() == {"player_id": "t1"}
    match = client.get("/api/matches").json()[0]
    assert match["result"] == "draw"
    assert (match["stats"]["kills"], match["stats"]["deaths"], match["stats"]["adr"]) == (1, 1, 50)
    client.put("/api/me", json={"player_id": None})
    assert client.get("/api/matches").json()[0]["stats"] is None


def test_match_details(client, match_id):
    match = client.get(f"/api/matches/{match_id}").json()
    assert (match["score_a"], match["score_b"], len(match["players"])) == (1, 1, 10)
    player = next(p for p in match["players"] if p["player_id"] == "t1")
    assert (player["name"], player["team"], player["sides"]["T"]["kills"]) == ("t1", "B", 1)

    duels = client.get(f"/api/matches/{match_id}/duels", params={"player": "t1"}).json()
    assert {(r["name"], r["won"], r["lost"]) for r in duels["rivals"]} == {("c1", 1, 0), ("c2", 0, 1)}
    assert client.get(f"/api/matches/{match_id}/duels", params={"player": "x"}).status_code == 404

    utility = client.get(f"/api/matches/{match_id}/utility").json()
    assert next(u for u in utility if u["player_id"] == "t1")["smoke_thrown"] == 1

    rounds = client.get(f"/api/matches/{match_id}/rounds").json()
    assert [r["winner"] for r in rounds] == ["T", "CT"]
    t1 = next(p for p in rounds[0]["players"] if p["player_id"] == "t1")
    assert (len(rounds[0]["players"]), t1["side"], t1["equipment_value"], t1["money"]) == (10, "T", 4000, 1000)
    assert rounds[0]["kills"][0]["second"] == 1.0


def test_heatmap_needs_the_radar_first(client, match_id, paths):
    url = f"/api/matches/{match_id}/heatmap"
    assert client.get(url, params={"player": "t1"}).json()["radar"] is None
    assert client.get("/api/maps/de_test/upper.png").status_code == 404
    install(paths)
    found = client.get(url, params={"player": "t1"}).json()
    assert found["radar"] == {"map_name": "de_test", "levels": ["upper"]}
    assert client.get("/api/maps/de_test/upper.png").content == b"png"
    assert client.get("/api/maps/de_test/lower.png").status_code == 404
    assert client.get("/api/maps/..%5Cx/upper.png").status_code in (404, 422)
    assert client.get(url, params={"player": "x"}).status_code == 404
    for file in paths.positions.iterdir():
        file.unlink()
    assert client.get(url, params={"player": "t1"}).status_code == 409


def test_replay(client, match_id, paths, monkeypatch):
    url = f"/api/matches/{match_id}/rounds/1/replay"
    assert client.get(url).json() == {"radar": None}
    install(paths)
    result = client.get(url).json()
    assert (len(result["players"]), result["end"]) == (10, 78.125)
    assert client.get(f"/api/matches/{match_id}/rounds/9/replay").status_code == 404
    with monkeypatch.context() as patch:
        patch.setattr(store, "DATA_VERSION", store.DATA_VERSION + 1)
        assert "Vuelve a importar" in client.get(url).json()["detail"]
    for file in paths.positions.iterdir():
        file.unlink()
    assert client.get(url).status_code == 409


def test_date_can_be_corrected_and_needs_a_time_zone(client, match_id):
    url = f"/api/matches/{match_id}"
    changed = client.patch(url, json={"played_at": "2026-02-03T20:00:00+01:00"}).json()
    assert (changed["played_at"], changed["played_at_source"]) == ("2026-02-03T19:00:00+00:00", "manual")
    assert client.patch(url, json={"played_at": "2026-02-03T20:00:00"}).status_code == 422


def test_delete_match(client, match_id):
    assert client.delete(f"/api/matches/{match_id}").status_code == 204
    assert client.delete(f"/api/matches/{match_id}").status_code == 404


def test_cancelling_errors(client):
    assert client.post("/api/imports/99/cancel").status_code == 404
    assert client.post("/api/imports", json={"paths": []}).status_code == 422


@pytest.mark.demo
@pytest.mark.skipif(not DEMOS, reason="no hay demos en ./demos")
@pytest.mark.xdist_group("api-real")
def test_importing_a_real_demo_twice_and_a_broken_one(paths, tmp_path):
    before = DEMOS[0].stat()
    broken = tmp_path / "rota.dem"
    broken.write_bytes(b"PBDEMS2\0" + b"\0" * 5000)
    with make_client(paths) as client:
        for entry in (DEMOS[0], broken, DEMOS[0]):
            assert len(client.post("/api/imports", json={"paths": [str(entry)]}).json()["accepted"]) == 1
            limit = time.monotonic() + 60
            while client.get("/api/imports").json()[0]["status"] in ("queued", "running"):
                assert time.monotonic() < limit
                time.sleep(0.05)
        again, failed, first = client.get("/api/imports").json()
        assert (first["status"], first["progress"]) == ("done", 1)
        assert failed["status"] == "failed" and "dañada" in failed["error"]
        assert (again["status"], again["match_id"]) == ("duplicate", first["match_id"])
        assert len(client.get("/api/matches").json()) == 1
        assert len(client.get(f"/api/matches/{first['match_id']}").json()["players"]) == 10
    assert len(list(paths.positions.glob("*.parquet"))) == 2  # posiciones y puntería
    after = DEMOS[0].stat()
    assert (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns)


def test_advice_of_a_match(client, match_id, paths):
    url = f"/api/matches/{match_id}/advice"
    assert client.get(url, params={"player": "x"}).status_code == 404
    points = client.get(url, params={"player": "t1"}).json()
    assert isinstance(points, list)
    assert client.get("/api/progress/advice").json() == {"matches": 0, "points": []}  # aún no he dicho quién soy
    client.put("/api/me", json={"player_id": "t1"})
    assert client.get("/api/progress/advice").json()["matches"] == 1
    assert client.get("/api/progress/advice", params={"map": "de_otro"}).json()["matches"] == 0
    for file in paths.positions.iterdir():
        file.unlink()
    assert client.get(url, params={"player": "t1"}).status_code == 409
    assert client.get("/api/progress/advice").json()["matches"] == 0


def test_progress(client, match_id):
    assert client.get("/api/progress").json() == {"maps": [], "periods": None}
    client.put("/api/me", json={"player_id": "t1"})
    found = client.get("/api/progress", params={"map": "de_otro"}).json()
    assert [(m["map_name"], m["matches"], m["kills"]) for m in found["maps"]] == [("de_test", 1, 1)]
    assert found["periods"] is None


def test_suspicion_works_without_geometry(client, match_id, paths):
    report = client.get(f"/api/matches/{match_id}/suspicion").json()
    assert report["geometry"] is False
    assert len(report["players"]) == 10
    assert {(p["score"], p["reaction"]) for p in report["players"]} == {(None, None)}
    connection = connect(paths.database)
    with connection:
        connection.execute("UPDATE matches SET data_version = 4")
    connection.close()
    assert client.get(f"/api/matches/{match_id}/suspicion").status_code == 409


def test_geometry_download_errors_are_explained(client, monkeypatch):
    from awpy import data

    def offline():
        raise OSError("sin red")

    monkeypatch.setattr(data, "latest_version", offline)
    response = client.post("/api/maps/de_test/geometry")
    assert response.status_code == 502
    assert "conexión a internet" in response.json()["detail"]
