"""SQLite 接続・スキーマ・repository。"""
import sqlite3

_SCHEMA = """
CREATE TABLE IF NOT EXISTS problems (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sgf TEXT NOT NULL,
    region TEXT NOT NULL,
    region_coords TEXT NOT NULL,
    to_play TEXT NOT NULL,
    theme TEXT NOT NULL,
    difficulty REAL NOT NULL,
    analysis_json TEXT NOT NULL,
    source_meta TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    problem_id INTEGER NOT NULL REFERENCES problems(id),
    started_at TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at TEXT,
    total_loss REAL,
    verdict TEXT
);
CREATE TABLE IF NOT EXISTS session_moves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    move_number INTEGER NOT NULL,
    move TEXT NOT NULL,
    player TEXT NOT NULL,
    point_loss REAL NOT NULL,
    analysis_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS source_games (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    sgf TEXT NOT NULL,
    fetched_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (source, external_id)
);
"""


def get_conn(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


def _row_to_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def insert_problem(conn: sqlite3.Connection, *, sgf: str, region: str,
                   region_coords: str, to_play: str, theme: str,
                   difficulty: float, analysis_json: str, source_meta: str) -> int:
    cur = conn.execute(
        "INSERT INTO problems (sgf, region, region_coords, to_play, theme,"
        " difficulty, analysis_json, source_meta)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (sgf, region, region_coords, to_play, theme, difficulty,
         analysis_json, source_meta),
    )
    conn.commit()
    return cur.lastrowid


# 難易度帯(急所の鋭さ): easy = ゆるい / medium / hard = 一手違いが大きい
_BAND_RANGES = {"easy": (None, 1.0), "medium": (1.0, 2.5),
                "hard": (2.5, None)}


def _problem_filters(theme: str | None, region: str | None,
                     band: str | None) -> tuple[str, list]:
    clause = " WHERE 1=1"
    params: list = []
    if theme is not None:
        clause += " AND theme = ?"
        params.append(theme)
    if region is not None:
        clause += " AND region = ?"
        params.append(region)
    if band in _BAND_RANGES:
        low, high = _BAND_RANGES[band]
        if low is not None:
            clause += " AND difficulty >= ?"
            params.append(low)
        if high is not None:
            clause += " AND difficulty < ?"
            params.append(high)
    return clause, params


def list_problems(conn: sqlite3.Connection, *, theme: str | None = None,
                  region: str | None = None, band: str | None = None,
                  limit: int | None = None, offset: int = 0) -> list[dict]:
    clause, params = _problem_filters(theme, region, band)
    query = f"SELECT * FROM problems{clause} ORDER BY difficulty DESC, id"
    if limit is not None:
        query += " LIMIT ? OFFSET ?"
        params.extend([limit, offset])
    return [dict(r) for r in conn.execute(query, params).fetchall()]


def count_problems(conn: sqlite3.Connection, *, theme: str | None = None,
                   region: str | None = None,
                   band: str | None = None) -> int:
    clause, params = _problem_filters(theme, region, band)
    row = conn.execute(f"SELECT COUNT(*) FROM problems{clause}",
                       params).fetchone()
    return row[0]


def get_problem(conn: sqlite3.Connection, problem_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM problems WHERE id = ?",
                       (problem_id,)).fetchone()
    return _row_to_dict(row)


def insert_session(conn: sqlite3.Connection, problem_id: int) -> int:
    cur = conn.execute("INSERT INTO sessions (problem_id) VALUES (?)",
                       (problem_id,))
    conn.commit()
    return cur.lastrowid


def finish_session(conn: sqlite3.Connection, session_id: int, *,
                   total_loss: float, verdict: str) -> None:
    conn.execute(
        "UPDATE sessions SET finished_at = datetime('now'),"
        " total_loss = ?, verdict = ? WHERE id = ?",
        (total_loss, verdict, session_id),
    )
    conn.commit()


def get_session(conn: sqlite3.Connection, session_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM sessions WHERE id = ?",
                       (session_id,)).fetchone()
    return _row_to_dict(row)


def insert_move(conn: sqlite3.Connection, session_id: int, *, move_number: int,
                move: str, player: str, point_loss: float,
                analysis_json: str) -> int:
    cur = conn.execute(
        "INSERT INTO session_moves (session_id, move_number, move, player,"
        " point_loss, analysis_json) VALUES (?, ?, ?, ?, ?, ?)",
        (session_id, move_number, move, player, point_loss, analysis_json),
    )
    conn.commit()
    return cur.lastrowid


def list_session_moves(conn: sqlite3.Connection, session_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM session_moves WHERE session_id = ? ORDER BY move_number",
        (session_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def insert_source_game(conn: sqlite3.Connection, *, source: str,
                       external_id: str, sgf: str) -> int | None:
    try:
        cur = conn.execute(
            "INSERT INTO source_games (source, external_id, sgf)"
            " VALUES (?, ?, ?)",
            (source, external_id, sgf),
        )
    except sqlite3.IntegrityError:
        return None
    conn.commit()
    return cur.lastrowid


def list_source_games(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM source_games ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def list_sessions(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT s.id, s.problem_id, s.started_at, s.finished_at,
               s.total_loss, s.verdict,
               p.region, p.theme, p.difficulty, p.to_play
        FROM sessions s JOIN problems p ON p.id = s.problem_id
        ORDER BY s.id DESC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def stats_timeseries(conn: sqlite3.Connection) -> list[dict]:
    """日ごと×テーマの成績推移(完了セッションのみ)。"""
    rows = conn.execute(
        """
        SELECT date(s.finished_at, 'localtime') AS day, p.theme,
               COUNT(*) AS attempts,
               AVG(s.total_loss) AS avg_loss,
               AVG(CASE WHEN s.verdict = 'best' THEN 1.0 ELSE 0.0 END) AS best_rate
        FROM sessions s JOIN problems p ON p.id = s.problem_id
        WHERE s.finished_at IS NOT NULL
        GROUP BY day, p.theme
        ORDER BY day, p.theme
        """
    ).fetchall()
    return [dict(r) for r in rows]


def stats_by_theme(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT p.theme, p.region, COUNT(*) AS attempts,
               AVG(s.total_loss) AS avg_loss,
               AVG(CASE WHEN s.verdict = 'best' THEN 1.0 ELSE 0.0 END) AS best_rate
        FROM sessions s JOIN problems p ON p.id = s.problem_id
        WHERE s.finished_at IS NOT NULL
        GROUP BY p.theme, p.region
        """
    ).fetchall()
    return [dict(r) for r in rows]
