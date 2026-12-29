from fastapi.testclient import TestClient

from cs2da.api import app as api
from cs2da.desktop.app import LocalServer, _claim_single_instance
from cs2da.paths import DataPaths


def test_only_one_window_per_data_folder(tmp_path):
    first = _claim_single_instance(DataPaths(tmp_path / "a"))
    assert first is not None
    assert _claim_single_instance(DataPaths(tmp_path / "a")) is None
    assert _claim_single_instance(DataPaths(tmp_path / "b")) is not None


def test_interface_loads_without_token_but_data_does_not(tmp_path, monkeypatch):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<p>interfaz</p>")
    monkeypatch.setattr(api, "WEB", web)
    with TestClient(api.create_app(DataPaths(tmp_path / "datos"), "x"), base_url="http://127.0.0.1") as client:
        assert "interfaz" in client.get("/").text
        assert client.get("/api/matches").status_code == 401


def test_local_server_starts_and_stops(tmp_path):
    server = LocalServer(DataPaths(tmp_path / "datos"))
    server.start()
    assert server.url.startswith("http://127.0.0.1:")
    server.stop()
    assert not server._thread.is_alive()
