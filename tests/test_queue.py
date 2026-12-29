import time

import pytest
from fake_workers import scripted

from cs2da.db import migrate
from cs2da.importer import ImportQueue
from cs2da.paths import DataPaths


@pytest.fixture
def paths(tmp_path):
    paths = DataPaths(tmp_path / "datos")
    paths.create()
    migrate(paths.database)
    return paths


@pytest.fixture
def queue(paths):
    queue = ImportQueue(paths, target=scripted)
    queue.start()
    yield queue
    queue.stop()


def demo(folder, name):
    path = folder / f"{name}.dem"
    path.write_bytes(b"x")
    return str(path)


def wait(queue, job_id, *states):
    limit = time.monotonic() + 20
    while time.monotonic() < limit:
        job = queue.get(job_id)
        if job["status"] in states:
            return job
        time.sleep(0.02)
    raise AssertionError(f"sigue en {job}")


FINISHED = ("done", "failed", "cancelled", "duplicate")


def test_one_bad_demo_does_not_stop_the_rest(queue, tmp_path):
    added = queue.add([demo(tmp_path, "muere"), demo(tmp_path, "mala"), demo(tmp_path, "ok")])
    jobs = [wait(queue, job["id"], *FINISHED) for job in added["accepted"]]
    assert [job["status"] for job in jobs] == ["failed", "failed", "cancelled"]
    assert "código 7" in jobs[0]["error"]
    assert jobs[1]["error"] == "La demo está dañada."


def test_cancel_running_and_queued_jobs(queue, tmp_path):
    first, second = queue.add([demo(tmp_path, "lenta1"), demo(tmp_path, "lenta2")])["accepted"]
    wait(queue, first["id"], "running")
    assert queue.get(second["id"])["status"] == "queued"  # solo una a la vez
    assert queue.cancel(second["id"])
    assert queue.cancel(first["id"])
    assert wait(queue, first["id"], *FINISHED)["status"] == "cancelled"
    assert queue.get(second["id"])["status"] == "cancelled"
    assert not queue.cancel(first["id"])
    queue.clear_finished()
    assert queue.jobs() == []


def test_cancelling_while_the_process_starts_does_not_block_the_queue(queue, tmp_path):
    first = queue.add([demo(tmp_path, "lenta")])["accepted"][0]
    while not queue.cancel(first["id"]):
        pass
    after = queue.add([demo(tmp_path, "mala")])["accepted"][0]
    assert wait(queue, after["id"], *FINISHED)["status"] == "failed"
    assert queue.get(first["id"])["status"] == "cancelled"


def test_rejected_entries_explain_why(queue, tmp_path):
    slow = demo(tmp_path, "lenta")
    empty = tmp_path / "vacia"
    empty.mkdir()
    queue.add([slow])
    result = queue.add([slow.upper(), str(empty), str(tmp_path / "foto.png"), str(tmp_path / "no.dem")])
    assert result["accepted"] == []
    assert [r["reason"] for r in result["rejected"]] == [
        "Ya está en la cola.",
        "La carpeta no contiene demos (.dem).",
        "Solo se admiten archivos .dem.",
        "El archivo no existe.",
    ]


def test_a_folder_adds_its_demos(queue, tmp_path):
    folder = tmp_path / "carpeta"
    folder.mkdir()
    (folder / "nota.txt").write_text("x")
    demo(folder, "b"), demo(folder, "a")
    assert [j["file_name"] for j in queue.add([str(folder)])["accepted"]] == ["a.dem", "b.dem"]


def test_interrupted_job_resumes_on_the_next_start(paths, tmp_path):
    first = ImportQueue(paths, target=scripted)
    first.start()
    job = first.add([demo(tmp_path, "lenta")])["accepted"][0]
    wait(first, job["id"], "running")
    first.stop()
    (paths.positions / "resto.tmp").write_bytes(b"x")
    second = ImportQueue(paths, target=scripted)
    second.start()
    assert wait(second, job["id"], "running")
    assert list(paths.positions.iterdir()) == []
    second.stop()
