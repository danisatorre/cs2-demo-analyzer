"""Consola: analiza demos y contrasta los resultados con el marcador del juego."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import polars as pl

from .metrics import duel_record, duels, player_rounds, summarize, utility
from .parser import DemoError, ParsedMatch, parse_demo
from .parser.reader import read_game_counters

COMPARED = ("kills", "deaths", "assists", "headshots", "damage", "utility_damage", "enemies_flashed")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="cs2da", description="Analiza demos de Counter-Strike 2.")
    parser.add_argument("ruta", type=Path, help="una demo (.dem) o una carpeta con demos")
    parser.add_argument("-j", "--jugador", help="nombre o SteamID64: añade bandos, duelos y granadas")
    parser.add_argument("--validar", action="store_true", help="compara con los contadores del juego")
    args = parser.parse_args(argv)

    demos = sorted(args.ruta.glob("*.dem")) if args.ruta.is_dir() else [args.ruta]
    if not demos:
        print(f"No hay demos en {args.ruta}", file=sys.stderr)
        return 1
    failures = 0
    for path in demos:
        try:
            started = time.perf_counter()
            match = parse_demo(path)
            seconds = time.perf_counter() - started
            report(match, args.jugador, seconds)
            if args.validar:
                print_comparison(match, read_game_counters(path))
        except DemoError as error:
            failures += 1
            print(f"\n✗ {path.name}: {error}", file=sys.stderr)
    return 1 if failures else 0


def report(match: ParsedMatch, wanted: str | None, seconds: float) -> None:
    info, score, names = match.info, match.score, match.names()
    source = "estimada" if info.played_at_source == "match_id" else "del archivo"
    print(
        f"\n{'═' * 78}\n{info.map_name}  {score['A']}-{score['B']}  ·  "
        f"{info.played_at.astimezone():%d/%m/%Y %H:%M} (fecha {source})  ·  leída en {seconds:.1f} s"
    )
    rows = player_rounds(match)
    totals = summarize(rows)
    team = dict(rows.select("player_id", "team").iter_rows())
    for name in ("A", "B"):
        print(f"\nEquipo {name} · {score[name]} rondas")
        table(
            ["Jugador", "Rondas", "K", "D", "A", "ADR", "KAST", "HS", "PK", "PM", "Trades", "Clutch", "2K/3K/4K/5K"],
            [
                [names[r["player_id"]], *_summary_cells(r)]
                for r in totals.iter_rows(named=True)
                if team[r["player_id"]] == name
            ],
        )
    if wanted:
        player = find_player(names, wanted)
        if player is None:
            print(f"\n«{wanted}» no juega esta partida.")
        else:
            player_report(match, rows, names, player)


def _summary_cells(r: dict) -> list:
    return [
        r["rounds"], r["kills"], r["deaths"], r["assists"], f"{r['adr']:.1f}", f"{r['kast']:.0f}%",
        "-" if r["hs_pct"] is None else f"{r['hs_pct']:.0f}%", r["opening_kills"], r["opening_deaths"],
        r["trade_kills"], f"{r['clutches_won']}/{r['clutches']}", f"{r['k2']}/{r['k3']}/{r['k4']}/{r['k5']}",
    ]  # fmt: skip


def player_report(match: ParsedMatch, rows: pl.DataFrame, names: dict[str, str], player: str) -> None:
    print(f"\n── {names[player]} ({player}) ──")
    sides = summarize(rows, by=("player_id", "side")).filter(pl.col("player_id") == player).sort("side")
    table(
        ["Bando", "Rondas", "K", "D", "A", "ADR", "KAST", "HS", "PK", "PM", "Trades", "Clutch", "2K/3K/4K/5K"],
        [[r["side"], *_summary_cells(r)] for r in sides.iter_rows(named=True)],
    )
    mine = duels(match, player)
    for title, by in (("Rival", "rival_id"), ("Arma que mató", "weapon"), ("Distancia", "band")):
        table(
            [title, "Ganados", "Perdidos", "%"],
            [
                [names.get(r[by], r[by]), r["won"], r["lost"], f"{r['win_pct']:.0f}%"]
                for r in duel_record(mine, by).iter_rows(named=True)
            ],
        )
    u = utility(match).row(by_predicate=pl.col("player_id") == player, named=True)
    print(
        f"\nGranadas: {u['flash_thrown']} flash, {u['he_thrown']} HE, {u['smoke_thrown']} humo, "
        f"{u['molotov_thrown']} molotov · daño HE {u['he_damage']}, fuego {u['fire_damage']}\n"
        f"Cegados: {u['enemies_flashed']} rivales ({u['enemy_blind_s']:.1f} s), "
        f"{u['mates_flashed']} compañeros ({u['mate_blind_s']:.1f} s), "
        f"a ti {u['self_flashed']} ({u['self_blind_s']:.1f} s)"
    )


def compare(match: ParsedMatch, counters: pl.DataFrame) -> pl.DataFrame:
    """Diferencias (nuestro valor − el del juego), una fila por jugador."""
    ours = summarize(player_rounds(match)).join(utility(match).select("player_id", "enemies_flashed"), on="player_id")
    joined = ours.join(counters, on="player_id", suffix="_game")
    return joined.select("player_id", *((pl.col(c).cast(pl.Int64) - pl.col(f"{c}_game")).alias(c) for c in COMPARED))


def print_comparison(match: ParsedMatch, counters: pl.DataFrame) -> None:
    names = match.names()
    print("\nDiferencia con los contadores del juego (0 = igual)")
    table(
        ["Jugador", "K", "D", "A", "HS", "Daño", "Daño util.", "Cegados"],
        [
            [names[r["player_id"]], *("–" if r[c] is None else r[c] for c in COMPARED)]
            for r in compare(match, counters).iter_rows(named=True)
        ],
    )


def find_player(names: dict[str, str], wanted: str) -> str | None:
    if wanted in names:
        return wanted
    return next((p for p, name in names.items() if name.casefold() == wanted.casefold()), None)


def table(header: list[str], rows: list[list]) -> None:
    cells = [header, *([str(c) for c in row] for row in rows)]
    widths = [max(len(row[i]) for row in cells) for i in range(len(header))]
    print()
    for row in cells:
        print("  ".join(c.ljust(w) if i == 0 else c.rjust(w) for i, (c, w) in enumerate(zip(row, widths, strict=True))))


if __name__ == "__main__":
    raise SystemExit(main())
