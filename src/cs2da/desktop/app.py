"""Ventana de escritorio: arranca la API local y muestra la interfaz con WebView2."""

from __future__ import annotations

import ctypes
import hashlib
import json
import multiprocessing
import secrets
import threading
import time

import uvicorn
import webview
from webview.dom import DOMEventHandler

from ..api.app import create_app
from ..api.server import open_socket
from ..db import NewerDatabaseError
from ..paths import DataPaths

TITLE = "CS2 Demo Analyzer"
_ALREADY_EXISTS = 183
_SW_RESTORE = 9
_NO_WEBVIEW = (
    "Falta Microsoft Edge WebView2, que Windows 11 suele traer instalado.\n\n"
    "Descárgalo de https://developer.microsoft.com/microsoft-edge/webview2/ y vuelve a abrir la aplicación."
)


class Bridge:
    """Lo que la página puede pedir a Windows: solo abrir los diálogos de selección."""

    def choose_demos(self) -> list[str]:
        return self._ask(webview.FileDialog.OPEN, allow_multiple=True, file_types=("Demos de CS2 (*.dem)",))

    def choose_folder(self) -> list[str]:
        return self._ask(webview.FileDialog.FOLDER)

    def _ask(self, kind: webview.FileDialog, **options: object) -> list[str]:
        return list(webview.windows[0].create_file_dialog(kind, **options) or [])


class LocalServer:
    """La API en un hilo de este proceso, en un puerto libre."""

    def __init__(self, paths: DataPaths) -> None:
        self._token = secrets.token_urlsafe(32)
        self._socket = open_socket()
        self._server = uvicorn.Server(uvicorn.Config(create_app(paths, self._token), log_config=None))
        self._thread = threading.Thread(target=self._server.run, kwargs={"sockets": [self._socket]}, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._socket.getsockname()[1]}/?token={self._token}"

    def start(self) -> None:
        self._thread.start()
        while not self._server.started:
            if not self._thread.is_alive():
                raise RuntimeError("No se pudo iniciar el servidor local.")
            time.sleep(0.01)

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=15)


def _accept_drops(window: webview.Window) -> None:
    """Solo Python conoce la ruta real de lo que se arrastra; se la pasa a la página como evento."""

    def dropped(event: dict) -> None:
        files = event.get("dataTransfer", {}).get("files", [])
        found = [file["pywebviewFullPath"] for file in files if file.get("pywebviewFullPath")]
        window.evaluate_js(f"window.dispatchEvent(new CustomEvent('demos-dropped', {{detail: {json.dumps(found)}}}))")

    window.dom.document.events.drop += DOMEventHandler(dropped, prevent_default=True)


def _claim_single_instance(paths: DataPaths) -> object | None:
    """Dos ventanas con los mismos datos se disputarían la cola. Devuelve None si ya hay una."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    name = hashlib.sha256(str(paths.root).lower().encode()).hexdigest()[:16]
    mutex = kernel.CreateMutexW(None, False, f"Local\\CS2DemoAnalyzer-{name}")
    return None if ctypes.get_last_error() == _ALREADY_EXISTS else mutex


def _show_existing_window() -> None:
    user = ctypes.WinDLL("user32")
    user.FindWindowW.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(user.FindWindowW(None, TITLE))
    if handle:
        user.ShowWindow(handle, _SW_RESTORE)
        user.SetForegroundWindow(handle)


def _has_webview2() -> bool:
    """Sin WebView2, pywebview usaría el motor de Internet Explorer y la ventana saldría en blanco."""
    from webview.platforms import winforms

    return winforms.is_chromium


def _show_error(message: str) -> None:
    ctypes.windll.user32.MessageBoxW(None, message, TITLE, 0x10)


def main() -> None:
    multiprocessing.freeze_support()
    paths = DataPaths.default()
    instance = _claim_single_instance(paths)
    if instance is None:
        _show_existing_window()
        return
    try:
        if not _has_webview2():
            _show_error(_NO_WEBVIEW)
            return
        server = LocalServer(paths)
        server.start()
    except NewerDatabaseError as error:
        _show_error(str(error))
        return
    except Exception as error:  # noqa: BLE001 - sin consola, el usuario no vería nada
        _show_error(f"No se pudo iniciar la aplicación.\n\n{error}")
        return
    try:
        window = webview.create_window(
            TITLE,
            server.url,
            js_api=Bridge(),
            width=1440,
            height=920,
            min_size=(960, 640),
            background_color="#141714",
            text_select=True,
        )
        window.events.loaded += lambda: _accept_drops(window)
        webview.start(gui="edgechromium")
    except Exception as error:  # noqa: BLE001 - sin consola, el usuario no vería nada
        _show_error(f"No se pudo abrir la ventana.\n\n{error}")
    finally:
        server.stop()


if __name__ == "__main__":
    main()
