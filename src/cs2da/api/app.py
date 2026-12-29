"""API local. Traduce peticiones HTTP a consultas y métricas; no contiene cálculos."""

# Sin `from __future__ import annotations`: FastAPI no podría resolver los tipos definidos en create_app.

import secrets
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import polars as pl
from fastapi import Depends, FastAPI, HTTPException, Query, Response, Security
from fastapi import Path as PathParam
from fastapi.responses import FileResponse
from fastapi.security import APIKeyHeader
from pydantic import AwareDatetime, BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles

from .. import maps
from ..db import connect, migrate, store
from ..importer import ImportQueue
from ..metrics import advice, duel_record, duels, heatmap, progress, replay, summarize, suspicion, utility
from ..parser.model import ParsedMatch
from ..paths import DataPaths

_ME = "me"
_NO_POSITIONS = "Falta el archivo de posiciones. Borra el análisis y vuelve a importar la demo."
MapName = Annotated[str, PathParam(pattern=r"^[a-z0-9_]+$")]
_OUTDATED = "Esta partida se importó con una versión anterior. Vuelve a importar la demo."
_ADVICE_MATCHES = 20  # cada partida cuesta unos 50 ms
WEB = Path(__file__).parent.parent / "web"


class ImportRequest(BaseModel):
    paths: list[str] = Field(min_length=1, description="Rutas absolutas de demos o carpetas")


class Me(BaseModel):
    player_id: str | None = Field(description="SteamID64 como texto; null para olvidarlo")


class MatchChanges(BaseModel):
    played_at: AwareDatetime


def create_app(paths: DataPaths, token: str, queue: ImportQueue | None = None) -> FastAPI:
    paths.create()
    migrate(paths.database)
    jobs = queue or ImportQueue(paths)
    suspicions: dict[tuple, list[dict]] = {}

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        jobs.start()
        yield
        jobs.stop()

    header = APIKeyHeader(name="X-Token", auto_error=False)

    def authorize(received: Annotated[str | None, Security(header)]) -> None:
        if received is None or not secrets.compare_digest(received.encode(), token.encode()):
            raise HTTPException(401, "Falta el token de sesión o no es válido.")

    def database() -> Iterator[sqlite3.Connection]:
        connection = connect(paths.database)
        try:
            yield connection
        finally:
            connection.close()

    Database = Annotated[sqlite3.Connection, Depends(database)]

    def requested_match(match_id: int, connection: Database) -> ParsedMatch:
        match = store.load_match(connection, match_id)
        if match is None:
            raise HTTPException(404, "La partida no existe.")
        return match

    Match = Annotated[ParsedMatch, Depends(requested_match)]

    app = FastAPI(title="CS2 Demo Analyzer", lifespan=lifespan, dependencies=[Depends(authorize)])
    # Impide que una web use un dominio propio apuntando a 127.0.0.1 para llegar a la API.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    # --- importación ---

    @app.post("/api/imports", status_code=202)
    def add_imports(request: ImportRequest) -> dict:
        return jobs.add(request.paths)

    @app.get("/api/imports")
    def list_imports() -> list[dict]:
        return jobs.jobs()

    @app.delete("/api/imports", status_code=204)
    def clear_imports() -> Response:
        """Limpia del historial los trabajos terminados. No borra partidas."""
        jobs.clear_finished()
        return Response(status_code=204)

    @app.post("/api/imports/{job_id}/cancel", status_code=202)
    def cancel_import(job_id: int) -> dict:
        if jobs.get(job_id) is None:
            raise HTTPException(404, "La importación no existe.")
        if not jobs.cancel(job_id):
            raise HTTPException(409, "La importación ya ha terminado.")
        return jobs.get(job_id)

    # --- jugadores ---

    @app.get("/api/players")
    def list_players(connection: Database) -> list[dict]:
        return store.list_players(connection)

    @app.get("/api/me")
    def get_me(connection: Database) -> Me:
        return Me(player_id=store.get_setting(connection, _ME))

    @app.put("/api/me")
    def set_me(me: Me, connection: Database) -> Me:
        if me.player_id is not None and me.player_id not in {p["player_id"] for p in store.list_players(connection)}:
            raise HTTPException(404, "Ese jugador no aparece en ninguna partida importada.")
        store.set_setting(connection, _ME, me.player_id)
        return me

    # --- partidas ---

    @app.get("/api/matches")
    def list_matches(connection: Database) -> list[dict]:
        """Todas las partidas y, si se ha elegido jugador, su resultado y sus totales en cada una."""
        me = store.get_setting(connection, _ME)
        matches = store.list_matches(connection, me)
        mine: dict[int, dict] = {}
        if me:
            totals = summarize(store.load_player_rounds(connection, player_id=me), by=("match_id",))
            mine = {row.pop("match_id"): row for row in totals.to_dicts()}
        return [match | {"stats": mine.get(match["id"])} for match in matches]

    @app.get("/api/matches/{match_id}")
    def get_match(match_id: int, connection: Database) -> dict:
        """Marcador y totales de cada jugador, en conjunto y por bando."""
        match = store.get_match(connection, match_id, store.get_setting(connection, _ME))
        if match is None:
            raise HTTPException(404, "La partida no existe.")
        rounds = store.load_player_rounds(connection, match_id=match_id)
        sides: dict[str, dict] = {}
        for row in summarize(rounds, by=("player_id", "side")).to_dicts():
            sides.setdefault(row.pop("player_id"), {})[row.pop("side")] = row
        people = store.match_players(connection, match_id)
        players = [
            row | people[row["player_id"]] | {"sides": sides[row["player_id"]]} for row in summarize(rounds).to_dicts()
        ]
        return match | {"players": players}

    @app.patch("/api/matches/{match_id}")
    def change_match(match_id: int, changes: MatchChanges, connection: Database) -> dict:
        if not store.set_played_at(connection, match_id, changes.played_at):
            raise HTTPException(404, "La partida no existe.")
        return store.get_match(connection, match_id, store.get_setting(connection, _ME))

    @app.delete("/api/matches/{match_id}", status_code=204)
    def delete_match(match_id: int, connection: Database) -> Response:
        """Borra el análisis guardado, nunca la demo."""
        if not store.delete_match(connection, paths, match_id):
            raise HTTPException(404, "La partida no existe.")
        return Response(status_code=204)

    @app.get("/api/matches/{match_id}/duels")
    def get_duels(match: Match, player: Annotated[str, Query(description="SteamID64")]) -> dict:
        names = _names_with(match, player)
        rows = duels(match, player)
        rivals = [r | {"name": names.get(r["rival_id"])} for r in duel_record(rows, "rival_id").to_dicts()]
        return {
            "rivals": rivals,
            "weapons": duel_record(rows, "weapon").to_dicts(),
            "distances": duel_record(rows, "band").to_dicts(),
            "duels": rows.to_dicts(),
        }

    @app.get("/api/matches/{match_id}/utility")
    def get_utility(match: Match) -> list[dict]:
        """Granadas de cada jugador, en conjunto y por bando."""
        sides: dict[str, dict] = {}
        for row in utility(match, by=("player_id", "side")).to_dicts():
            sides.setdefault(row.pop("player_id"), {})[row.pop("side")] = row
        return [row | {"sides": sides[row["player_id"]]} for row in utility(match).to_dicts()]

    @app.get("/api/matches/{match_id}/heatmap")
    def get_heatmap(match: Match, player: Annotated[str, Query(description="SteamID64")]) -> dict:
        """Puntos sobre el radar. ``radar`` es null si aún no se ha descargado."""
        names = _names_with(match, player)
        radar = maps.find_radar(paths, match.info.map_name)
        if radar is None:
            return {"radar": None, "events": [], "positions": {}}
        try:
            sampled = store.load_positions(paths, match, player_id=player)
        except FileNotFoundError:
            raise HTTPException(409, _NO_POSITIONS) from None
        events = heatmap.events(match, player, radar).to_dicts()
        return {
            "radar": {"map_name": radar.map_name, "levels": radar.levels},
            "events": [event | {"rival": names.get(event["rival_id"])} for event in events],
            # Por columnas: son miles de puntos y así ocupan mucho menos.
            "positions": heatmap.positions(match, sampled, player, radar).to_dict(as_series=False),
            "positions_per_second": heatmap.POSITIONS_PER_SECOND,
        }

    @app.get("/api/matches/{match_id}/advice")
    def get_advice(match: Match, player: Annotated[str, Query(description="SteamID64")]) -> list[dict]:
        """Puntos de mejora del jugador en la partida, con los datos y las rondas que los justifican."""
        _names_with(match, player)
        try:
            return advice.advise([_tally(match, player)])
        except FileNotFoundError:
            raise HTTPException(409, _NO_POSITIONS) from None

    def _tally(match: ParsedMatch, player: str) -> pl.DataFrame:
        return advice.tally(match, advice.signals(match, store.load_positions(paths, match)), player)

    @app.get("/api/matches/{match_id}/suspicion")
    def get_suspicion(match_id: int, match: Match, connection: Database) -> dict:
        """Índice de sospecha de cada jugador. Sin la geometría del mapa faltan señales y ``geometry`` es false."""
        if store.get_match(connection, match_id)["outdated"]:
            raise HTTPException(409, _OUTDATED)
        mesh = maps.find_mesh(paths, match.info.map_name)
        key = (match.info.sha256, mesh)
        if key not in suspicions:  # cuesta alrededor de un segundo
            try:
                positions, aim = store.load_positions(paths, match), store.load_aim(paths, match)
            except FileNotFoundError:
                raise HTTPException(409, _NO_POSITIONS) from None
            sight = maps.load_sight(mesh) if mesh else None
            suspicions[key] = suspicion.analyse(match, positions, aim, sight)
        return {"geometry": mesh is not None, "players": suspicions[key]}

    # --- evolución ---

    @app.get("/api/progress")
    def get_progress(connection: Database, map_name: Annotated[str | None, Query(alias="map")] = None) -> dict:
        """Mis partidas agregadas por mapa y periodo. ``map`` limita el periodo, no la tabla de mapas."""
        me, matches = _my_matches(connection)
        rounds = store.load_player_rounds(connection, player_id=me) if matches else None
        chosen = [m for m in matches if map_name in (None, m["map_name"])]
        return {
            "maps": progress.by_map(rounds, matches) if matches else [],
            "periods": progress.by_period(rounds, chosen) if chosen else None,
        }

    @app.get("/api/progress/advice")
    def get_repeated_advice(connection: Database, map_name: Annotated[str | None, Query(alias="map")] = None) -> dict:
        """Puntos de mejora sumando mis últimas partidas. Se saltan las que han perdido sus posiciones."""
        me, matches = _my_matches(connection)
        tallies = []
        for match in [m for m in matches if map_name in (None, m["map_name"])][:_ADVICE_MATCHES]:
            try:
                tallies.append(_tally(store.load_match(connection, match["id"]), me))
            except FileNotFoundError:
                continue
        return {"matches": len(tallies), "points": advice.advise(tallies)}

    def _my_matches(connection: sqlite3.Connection) -> tuple[str | None, list[dict]]:
        me = store.get_setting(connection, _ME)
        return me, [m for m in store.list_matches(connection, me) if m["player_team"]] if me else []

    # --- mapas: lo único de la aplicación que usa internet ---

    @app.post("/api/maps/{map_name}/download")
    def download_map(map_name: MapName) -> dict:
        """Descarga los radares de todos los mapas."""
        try:
            radar = maps.download(paths, map_name)
        except maps.DownloadError as error:
            raise HTTPException(502, str(error)) from error
        return {"map_name": radar.map_name, "levels": radar.levels}

    @app.post("/api/maps/{map_name}/geometry", status_code=204)
    def download_geometry(map_name: MapName) -> Response:
        """Descarga la geometría 3D de todos los mapas, para saber qué se veía."""
        try:
            maps.download_mesh(paths, map_name)
        except maps.DownloadError as error:
            raise HTTPException(502, str(error)) from error
        return Response(status_code=204)

    @app.get("/api/maps/{map_name}/{level}.png")
    def get_radar(map_name: MapName, level: str) -> FileResponse:
        radar = maps.find_radar(paths, map_name)
        if radar is None or level not in radar.images:
            raise HTTPException(404, "El radar no está descargado.")
        return FileResponse(radar.images[level], media_type="image/png")

    @app.get("/api/matches/{match_id}/rounds")
    def get_rounds(match: Match) -> list[dict]:
        """Cada ronda con su economía, kills y bomba. Los segundos cuentan desde el fin de la compra."""
        by_round: dict[int, dict] = {
            row["round"]: row | {"players": [], "kills": [], "bomb": []} for row in match.rounds.to_dicts()
        }
        for row in match.round_players.drop("name").to_dicts():
            by_round[row.pop("round")]["players"].append(row)
        for key, frame in (("kills", match.kills), ("bomb", match.bomb)):
            for event in frame.to_dicts():
                round_ = by_round[event["round"]]
                event["second"] = (event["tick"] - round_["freeze_end_tick"]) / match.info.tick_rate
                round_[key].append(event)
        return list(by_round.values())

    @app.get("/api/matches/{match_id}/rounds/{number}/replay")
    def get_replay(match_id: int, number: int, match: Match, connection: Database) -> dict:
        """Todo lo que se mueve en una ronda. ``radar`` es null si aún no se ha descargado."""
        if number not in match.rounds["round"]:
            raise HTTPException(404, "La ronda no existe.")
        if store.get_match(connection, match_id)["outdated"]:
            raise HTTPException(409, _OUTDATED)
        radar = maps.find_radar(paths, match.info.map_name)
        if radar is None:
            return {"radar": None}
        try:
            positions = store.load_positions(paths, match, round=number)
        except FileNotFoundError:
            raise HTTPException(409, _NO_POSITIONS) from None
        trajectories = store.load_trajectories(connection, match_id, number)
        return {
            "radar": {"map_name": radar.map_name, "levels": radar.levels},
            **replay.build(match, number, positions, trajectories, radar),
        }

    # La interfaz compilada. No necesita token porque no contiene datos.
    if WEB.is_dir():
        app.mount("/", StaticFiles(directory=WEB, html=True), name="interfaz")
    return app


def _names_with(match: ParsedMatch, player: str) -> dict[str, str]:
    names = match.names()
    if player not in names:
        raise HTTPException(404, "Ese jugador no participa en la partida.")
    return names
