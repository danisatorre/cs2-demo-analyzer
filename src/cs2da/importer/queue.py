"""Cola de importación: una demo cada vez, en segundo plano y con el estado en la base de datos."""

from __future__ import annotations

import multiprocessing
import threading
from collections.abc import Callable
from pathlib import Path

from ..db import connect
from ..db.store import now
from ..paths import DataPaths
from .worker import run_import

ACTIVE = ("queued", "running")


class ImportQueue:
    def __init__(self, paths: DataPaths, target: Callable = run_import) -> None:
        self._paths = paths
        self._target = target
        self._context = multiprocessing.get_context("spawn")
        self._wake = threading.Event()
        self._stopping = threading.Event()
        self._lock = threading.Lock()
        self._cancelled: set[int] = set()
        self._thread = threading.Thread(target=self._run, name="importador", daemon=True)

    def start(self) -> None:
        # Lo que quedó a medias al cerrar la aplicación vuelve a la cola.
        self._execute("UPDATE import_jobs SET status = 'queued', stage = NULL, progress = 0 WHERE status = 'running'")
        for leftover in self._paths.positions.glob("*.tmp"):
            leftover.unlink(missing_ok=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        self._wake.set()
        self._thread.join(timeout=10)

    def add(self, entries: list[str]) -> dict:
        """Encola demos sueltas o todas las de una carpeta (sin subcarpetas)."""
        accepted: list[int] = []
        rejected: list[dict] = []
        for entry in entries:
            path = Path(entry)
            if path.is_dir():
                demos = sorted(p for p in path.iterdir() if p.suffix.lower() == ".dem" and p.is_file())
                if not demos:
                    rejected.append({"path": entry, "reason": "La carpeta no contiene demos (.dem)."})
            elif path.suffix.lower() != ".dem":
                rejected.append({"path": entry, "reason": "Solo se admiten archivos .dem."})
                continue
            elif not path.is_file():
                rejected.append({"path": entry, "reason": "El archivo no existe."})
                continue
            else:
                demos = [path]
            for demo in demos:
                job_id = self._add_one(demo.resolve())
                if job_id is None:
                    rejected.append({"path": str(demo), "reason": "Ya está en la cola."})
                else:
                    accepted.append(job_id)
        self._wake.set()
        return {"accepted": [self.get(job_id) for job_id in accepted], "rejected": rejected}

    def _add_one(self, demo: Path) -> int | None:
        connection = connect(self._paths.database)
        try:
            with self._lock, connection:
                queued = connection.execute(
                    "SELECT 1 FROM import_jobs WHERE status IN (?, ?) AND path = ? COLLATE NOCASE", (*ACTIVE, str(demo))
                ).fetchone()
                if queued:
                    return None
                return connection.execute(
                    "INSERT INTO import_jobs (path, file_name, status, created_at) VALUES (?, ?, 'queued', ?)",
                    (str(demo), demo.name, now()),
                ).lastrowid
        finally:
            connection.close()

    def jobs(self) -> list[dict]:
        return self._query("SELECT * FROM import_jobs ORDER BY id DESC")

    def get(self, job_id: int) -> dict | None:
        return next(iter(self._query("SELECT * FROM import_jobs WHERE id = ?", job_id)), None)

    def cancel(self, job_id: int) -> bool:
        """Cancela un trabajo en cola o en marcha. Devuelve False si no existe o ya había terminado."""
        with self._lock:
            waiting = self._execute(
                "UPDATE import_jobs SET status = 'cancelled', finished_at = ? WHERE id = ? AND status = 'queued'",
                now(),
                job_id,
            )
            if waiting:
                return True
            job = self.get(job_id)
            if job is None or job["status"] != "running":
                return False
            self._cancelled.add(job_id)
            return True

    def clear_finished(self) -> None:
        self._execute("DELETE FROM import_jobs WHERE status NOT IN (?, ?)", *ACTIVE)

    # --- hilo de trabajo ---

    def _run(self) -> None:
        while not self._stopping.is_set():
            self._wake.clear()
            job = self._take_next()
            if job is None:
                self._wake.wait()
                continue
            result = self._process(job)
            if result is not None:  # None: la aplicación se está cerrando y el trabajo se reanudará
                self._finish(job["id"], *result)

    def _take_next(self) -> dict | None:
        with self._lock:
            job = next(iter(self._query("SELECT * FROM import_jobs WHERE status = 'queued' ORDER BY id LIMIT 1")), None)
            if job:
                self._execute("UPDATE import_jobs SET status = 'running' WHERE id = ?", job["id"])
            return job

    def _process(self, job: dict) -> tuple | None:
        receiver, sender = self._context.Pipe(duplex=False)
        process = self._context.Process(
            target=self._target, args=(job["path"], str(self._paths.root), sender), daemon=True
        )
        process.start()
        sender.close()  # así el fin del proceso cierra el canal y recv() no se queda esperando
        result = None
        interrupted = False
        try:
            while True:
                if not interrupted and (self._stopping.is_set() or job["id"] in self._cancelled):
                    interrupted = True
                    process.terminate()
                # Si el proceso muere mientras arranca, Windows deja el canal abierto y nunca llega EOFError.
                alive = process.is_alive()
                if not receiver.poll(0.1):
                    if alive:
                        continue
                    break
                message = receiver.recv()
                if message[0] == "progress":
                    self._execute(
                        "UPDATE import_jobs SET stage = ?, progress = ? WHERE id = ?", message[1], message[2], job["id"]
                    )
                else:
                    result = message
        except (EOFError, OSError):
            pass
        finally:
            receiver.close()
            process.join()
        # Si terminó justo antes de cancelarse, la partida ya está guardada y manda el resultado.
        if result is not None:
            return result
        if self._stopping.is_set():
            return None
        if interrupted:
            return "cancelled", None
        return "failed", f"El análisis se cerró de forma inesperada (código {process.exitcode})."

    def _finish(self, job_id: int, status: str, detail: int | str | None) -> None:
        with self._lock:
            self._cancelled.discard(job_id)
            error = detail if status == "failed" else None
            match_id = detail if status in ("done", "duplicate") else None
            self._execute(
                """UPDATE import_jobs SET status = ?, error = ?, match_id = ?, stage = NULL, finished_at = ?,
                       progress = CASE WHEN ? THEN 1 ELSE progress END WHERE id = ?""",
                status, error, match_id, now(), match_id is not None, job_id,
            )  # fmt: skip

    def _query(self, sql: str, *args: object) -> list[dict]:
        connection = connect(self._paths.database)
        try:
            return [dict(row) for row in connection.execute(sql, args)]
        finally:
            connection.close()

    def _execute(self, sql: str, *args: object) -> int:
        connection = connect(self._paths.database)
        try:
            with connection:
                return connection.execute(sql, args).rowcount
        finally:
            connection.close()
