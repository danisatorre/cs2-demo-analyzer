from fastapi.testclient import TestClient

from cs2da.api import app as api
from cs2da.desktop import app as desktop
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


def test_missing_webview2_is_explained_instead_of_opening_a_blank_window(tmp_path, monkeypatch):
    shown = []
    monkeypatch.setenv("CS2DA_DATA_DIR", str(tmp_path / "datos"))
    monkeypatch.setattr(desktop, "_has_webview2", lambda: False)
    monkeypatch.setattr(desktop, "_show_error", shown.append)
    monkeypatch.setattr(desktop.webview, "create_window", lambda *a, **k: shown.append("ventana"))
    desktop.main()
    assert len(shown) == 1 and "WebView2" in shown[0]
