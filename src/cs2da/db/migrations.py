"""Esquema de la base de datos. Cada migración se aplica una vez y no se edita después de publicarla."""

MIGRATIONS = [
    # 1: esquema inicial. Los SteamID64 son siempre TEXT.
    """
    CREATE TABLE settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    ) STRICT;

    CREATE TABLE matches (
        id INTEGER PRIMARY KEY,
        sha256 TEXT NOT NULL UNIQUE,
        file_name TEXT NOT NULL,
        map_name TEXT NOT NULL,
        tick_rate REAL NOT NULL,
        played_at TEXT NOT NULL,
        played_at_source TEXT NOT NULL CHECK (played_at_source IN ('match_id', 'file', 'manual')),
        server_name TEXT,
        score_a INTEGER NOT NULL,
        score_b INTEGER NOT NULL,
        parser_version TEXT NOT NULL,
        data_version INTEGER NOT NULL,
        imported_at TEXT NOT NULL
    ) STRICT;
    CREATE INDEX matches_played_at ON matches (played_at);

    CREATE TABLE import_jobs (
        id INTEGER PRIMARY KEY,
        path TEXT NOT NULL,
        file_name TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'done', 'duplicate', 'failed', 'cancelled')),
        stage TEXT,
        progress REAL NOT NULL DEFAULT 0,
        error TEXT,
        match_id INTEGER REFERENCES matches (id) ON DELETE SET NULL,
        created_at TEXT NOT NULL,
        finished_at TEXT
    ) STRICT;
    CREATE INDEX import_jobs_status ON import_jobs (status);

    CREATE TABLE match_players (
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        player_id TEXT NOT NULL,
        name TEXT NOT NULL,
        team TEXT NOT NULL,
        PRIMARY KEY (match_id, player_id)
    ) STRICT, WITHOUT ROWID;
    CREATE INDEX match_players_player ON match_players (player_id);

    CREATE TABLE rounds (
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        round INTEGER NOT NULL,
        start_tick INTEGER NOT NULL,
        freeze_end_tick INTEGER NOT NULL,
        end_tick INTEGER NOT NULL,
        close_tick INTEGER NOT NULL,
        winner TEXT NOT NULL,
        reason TEXT,
        ct_team TEXT NOT NULL,
        winner_team TEXT NOT NULL,
        PRIMARY KEY (match_id, round)
    ) STRICT, WITHOUT ROWID;

    -- Quién jugó cada ronda, su economía y sus métricas.
    CREATE TABLE round_players (
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        round INTEGER NOT NULL,
        player_id TEXT NOT NULL,
        name TEXT NOT NULL,
        side TEXT NOT NULL,
        team TEXT NOT NULL,
        equipment_value INTEGER,
        money INTEGER,
        won INTEGER NOT NULL,
        kills INTEGER NOT NULL,
        deaths INTEGER NOT NULL,
        assists INTEGER NOT NULL,
        headshots INTEGER NOT NULL,
        damage INTEGER NOT NULL,
        utility_damage INTEGER NOT NULL,
        opening_kill INTEGER NOT NULL,
        opening_death INTEGER NOT NULL,
        trade_kills INTEGER NOT NULL,
        traded_death INTEGER NOT NULL,
        survived INTEGER NOT NULL,
        kast INTEGER NOT NULL,
        clutch_vs INTEGER,
        clutch_won INTEGER,
        PRIMARY KEY (match_id, round, player_id)
    ) STRICT, WITHOUT ROWID;
    CREATE INDEX round_players_player ON round_players (player_id, match_id);

    CREATE TABLE kills (
        id INTEGER PRIMARY KEY,
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        round INTEGER NOT NULL,
        tick INTEGER NOT NULL,
        attacker_id TEXT,
        attacker_side TEXT,
        victim_id TEXT,
        victim_side TEXT,
        assister_id TEXT,
        assister_side TEXT,
        assist_flash INTEGER,
        weapon TEXT,
        headshot INTEGER,
        attacker_x REAL,
        attacker_y REAL,
        attacker_z REAL,
        victim_x REAL,
        victim_y REAL,
        victim_z REAL,
        distance_m REAL
    ) STRICT;
    CREATE INDEX kills_match ON kills (match_id);

    CREATE TABLE damages (
        id INTEGER PRIMARY KEY,
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        round INTEGER NOT NULL,
        tick INTEGER NOT NULL,
        attacker_id TEXT,
        attacker_side TEXT,
        victim_id TEXT,
        victim_side TEXT,
        weapon TEXT,
        hitgroup TEXT,
        damage INTEGER NOT NULL
    ) STRICT;
    CREATE INDEX damages_match ON damages (match_id);

    CREATE TABLE blinds (
        id INTEGER PRIMARY KEY,
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        round INTEGER NOT NULL,
        tick INTEGER NOT NULL,
        attacker_id TEXT,
        attacker_side TEXT,
        victim_id TEXT,
        victim_side TEXT,
        duration REAL NOT NULL
    ) STRICT;
    CREATE INDEX blinds_match ON blinds (match_id);

    CREATE TABLE grenades (
        id INTEGER PRIMARY KEY,
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        round INTEGER NOT NULL,
        tick INTEGER NOT NULL,
        player_id TEXT,
        side TEXT,
        type TEXT NOT NULL
    ) STRICT;
    CREATE INDEX grenades_match ON grenades (match_id);

    CREATE TABLE bomb_events (
        id INTEGER PRIMARY KEY,
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        round INTEGER NOT NULL,
        tick INTEGER NOT NULL,
        event TEXT NOT NULL,
        player_id TEXT,
        site TEXT
    ) STRICT;
    CREATE INDEX bomb_events_match ON bomb_events (match_id);
    """,
    # 2: lo que necesita la repetición de cada ronda.
    """
    ALTER TABLE bomb_events ADD COLUMN x REAL;
    ALTER TABLE bomb_events ADD COLUMN y REAL;
    ALTER TABLE bomb_events ADD COLUMN z REAL;

    CREATE TABLE grenade_effects (
        id INTEGER PRIMARY KEY,
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        round INTEGER NOT NULL,
        tick INTEGER NOT NULL,
        end_tick INTEGER NOT NULL,
        player_id TEXT,
        side TEXT,
        type TEXT NOT NULL,
        x REAL NOT NULL,
        y REAL NOT NULL,
        z REAL NOT NULL
    ) STRICT;
    CREATE INDEX grenade_effects_match ON grenade_effects (match_id);

    CREATE TABLE trajectories (
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        round INTEGER NOT NULL,
        grenade INTEGER NOT NULL,
        tick INTEGER NOT NULL,
        player_id TEXT,
        side TEXT,
        type TEXT NOT NULL,
        x REAL NOT NULL,
        y REAL NOT NULL,
        z REAL NOT NULL,
        PRIMARY KEY (match_id, round, grenade, tick)
    ) STRICT, WITHOUT ROWID;
    """,
    # 3: lo que necesita el índice de sospecha.
    """
    ALTER TABLE kills ADD COLUMN through_smoke INTEGER;
    ALTER TABLE kills ADD COLUMN penetrated INTEGER;

    CREATE TABLE shots (
        id INTEGER PRIMARY KEY,
        match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
        round INTEGER NOT NULL,
        tick INTEGER NOT NULL,
        player_id TEXT NOT NULL,
        weapon TEXT NOT NULL,
        yaw REAL NOT NULL,
        pitch REAL NOT NULL
    ) STRICT;
    CREATE INDEX shots_match ON shots (match_id);
    """,
]
