# 囲碁 隅・辺攻防トレーナー(go-go)実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** KataGo を相手に隅・辺の実戦頻出形の攻防を練習し、目数損ベースの振り返りができる Docker 完結のローカル Web アプリを作る。

**Architecture:** FastAPI backend が KataGo Analysis Engine(CPU/Eigen)をサブプロセス管理し、SQLite に問題・セッションを保存。React+TS+Vite frontend を nginx が配信し `/api` を backend にプロキシ。問題は公開棋譜(OGS API)から自動生成。

**Tech Stack:** Python 3.12 / FastAPI / sgfmill / SQLite(標準 sqlite3)/ KataGo Analysis Engine (Eigen), React 18 / TypeScript / Vite / Vitest / Playwright, Docker Compose

**Spec:** `docs/superpowers/specs/2026-07-20-go-corner-side-trainer-design.md`

## Global Constraints

- API レスポンスは必ず `{"success": bool, "data": ..., "error": str|null}` エンベロープ(spec「API 概要」)
- 判定閾値: 損 1 目未満=`best`、3 目未満=`ok`、3 目以上=`bad`。定数 `JUDGE_BEST_THRESHOLD = 1.0` / `JUDGE_OK_THRESHOLD = 3.0` を `backend/app/constants.py` に一元定義
- 盤は 19 路固定(`BOARD_SIZE = 19`)
- イミュータブル方針: 既存オブジェクトを変更せず新しいオブジェクトを返す(dataclass は `frozen=True` を基本)
- ファイルは 800 行以下、関数は 50 行以下、ネスト 4 段以下
- コミットは conventional commits(`feat:` `fix:` `test:` `chore:` …)、Co-Authored-By 等の attribution は付けない
- Python は type hints 必須。テストは pytest / AAA パターン、カバレッジ 80% 以上
- KataGo 実プロセスはユニットテストでは起動しない(モック)。実起動は Docker 検証タスクでのみ行う

## ディレクトリ構成(最終形)

```
backend/
  app/
    __init__.py
    main.py            # FastAPI app 組み立て
    constants.py       # 閾値・盤サイズ等
    envelope.py        # 共通レスポンス
    db.py              # SQLite 接続 + スキーマ + repository
    katago/
      __init__.py
      protocol.py      # クエリ生成・応答パース(純関数)
      engine.py        # サブプロセス管理・キュー・再起動
    sgf/
      __init__.py
      board.py         # 盤面再生(sgfmill ラッパ)
      fetcher.py       # OGS API から棋譜取得
    problems/
      __init__.py
      extractor.py     # 隅・辺の戦闘局面抽出
      pattern.py       # 局所パターンハッシュ
      generator.py     # 生成パイプライン(事前解析・難易度・保存)
    sessions/
      __init__.py
      judge.py         # 目数損判定(純関数)
      service.py       # 攻防セッション進行
    api/
      __init__.py
      problems.py      # /api/problems*
      sessions.py      # /api/sessions*
      stats.py         # /api/stats
  tests/               # test_*.py(app/ とミラー構成)
  requirements.txt
  Dockerfile
frontend/
  src/
    api/client.ts      # fetch ラッパ(エンベロープ処理)
    types.ts           # API 型定義
    components/
      Board.tsx        # SVG 19路盤(石・ハイライト・PV・ownership 描画)
      ScoreGraph.tsx   # 目数リード/勝率グラフ
    pages/
      ProblemList.tsx
      Practice.tsx
      Review.tsx
      Stats.tsx
    App.tsx
    main.tsx
  tests/               # Vitest
  package.json
  vite.config.ts
  nginx.conf
  Dockerfile
e2e/
  practice-flow.spec.ts
  playwright.config.ts
docker-compose.yml
README.md
```

---

### Task 1: backend 骨格(FastAPI + エンベロープ + 定数 + ヘルスチェック)

**Files:**
- Create: `backend/requirements.txt`, `backend/app/__init__.py`, `backend/app/constants.py`, `backend/app/envelope.py`, `backend/app/main.py`, `backend/pytest.ini`, `.gitignore`
- Test: `backend/tests/test_envelope.py`, `backend/tests/test_health.py`

**Interfaces:**
- Produces: `ok(data) -> dict` / `err(message) -> dict`(envelope.py)、`app`(main.py の FastAPI インスタンス)、定数 `JUDGE_BEST_THRESHOLD`, `JUDGE_OK_THRESHOLD`, `BOARD_SIZE`

- [ ] **Step 1: セットアップ**

```bash
mkdir -p backend/app backend/tests && cd backend
python3 -m venv .venv && source .venv/bin/activate
```

`backend/requirements.txt`:

```
fastapi==0.115.*
uvicorn[standard]==0.30.*
sgfmill==1.1.1
httpx==0.27.*
pytest==8.*
pytest-cov==5.*
pytest-asyncio==0.24.*
```

```bash
pip install -r requirements.txt
```

リポジトリ直下に `.gitignore` を作成:

```
.venv/
__pycache__/
*.pyc
node_modules/
dist/
data/
.coverage
```

- [ ] **Step 2: 失敗するテストを書く**

`backend/tests/test_envelope.py`:

```python
from app.envelope import ok, err


def test_ok_wraps_data_in_success_envelope():
    # Arrange / Act
    result = ok({"x": 1})
    # Assert
    assert result == {"success": True, "data": {"x": 1}, "error": None}


def test_err_wraps_message_in_failure_envelope():
    result = err("boom")
    assert result == {"success": False, "data": None, "error": "boom"}
```

`backend/tests/test_health.py`:

```python
from fastapi.testclient import TestClient

from app.main import app


def test_health_returns_ok_envelope():
    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"success": True, "data": {"status": "ok"}, "error": None}
```

`backend/pytest.ini`:

```ini
[pytest]
pythonpath = .
testpaths = tests
```

- [ ] **Step 3: 失敗を確認**

Run: `cd backend && python -m pytest tests/ -v`
Expected: FAIL(`ModuleNotFoundError: app.envelope` / `app.main`)

- [ ] **Step 4: 実装**

`backend/app/__init__.py`: 空ファイル。

`backend/app/constants.py`:

```python
"""アプリ全体で共有する定数。判定閾値は spec の決定値。"""

BOARD_SIZE = 19

JUDGE_BEST_THRESHOLD = 1.0  # 損失がこの目数未満なら best
JUDGE_OK_THRESHOLD = 3.0    # この目数未満なら ok、以上は bad
```

`backend/app/envelope.py`:

```python
"""API 共通レスポンスエンベロープ。"""
from typing import Any


def ok(data: Any) -> dict:
    return {"success": True, "data": data, "error": None}


def err(message: str) -> dict:
    return {"success": False, "data": None, "error": message}
```

`backend/app/main.py`:

```python
from fastapi import FastAPI

from app.envelope import ok

app = FastAPI(title="go-go")


@app.get("/api/health")
def health() -> dict:
    return ok({"status": "ok"})
```

- [ ] **Step 5: テストが通ることを確認**

Run: `cd backend && python -m pytest tests/ -v`
Expected: 3 passed

- [ ] **Step 6: Commit**

```bash
git add backend/ .gitignore
git commit -m "feat: FastAPI骨格とレスポンスエンベロープを追加"
```

---

### Task 2: SQLite スキーマ + repository

**Files:**
- Create: `backend/app/db.py`
- Test: `backend/tests/test_db.py`

**Interfaces:**
- Produces:
  - `get_conn(db_path: str) -> sqlite3.Connection`(スキーマ初期化込み、`row_factory=sqlite3.Row`)
  - `insert_problem(conn, *, sgf: str, region: str, region_coords: str, to_play: str, theme: str, difficulty: float, analysis_json: str, source_meta: str) -> int`
  - `list_problems(conn, *, theme: str | None = None, region: str | None = None) -> list[dict]`
  - `get_problem(conn, problem_id: int) -> dict | None`
  - `insert_session(conn, problem_id: int) -> int`
  - `finish_session(conn, session_id: int, *, total_loss: float, verdict: str) -> None`
  - `insert_move(conn, session_id: int, *, move_number: int, move: str, player: str, point_loss: float, analysis_json: str) -> int`
  - `get_session(conn, session_id: int) -> dict | None` / `list_session_moves(conn, session_id: int) -> list[dict]`
  - `insert_source_game(conn, *, source: str, external_id: str, sgf: str) -> int | None`(重複は None)
  - `list_source_games(conn) -> list[dict]`
  - `stats_by_theme(conn) -> list[dict]`(theme, region, attempts, avg_loss, best_rate)

region は `"corner"|"side"`、region_coords は `"c0,r0,c1,r1"` 形式(0-indexed 矩形)、to_play/player は `"b"|"w"`、theme は `"attack"|"defense"`、verdict は `"best"|"ok"|"bad"`。

- [ ] **Step 1: 失敗するテストを書く**

`backend/tests/test_db.py`:

```python
from app import db


def make_conn():
    return db.get_conn(":memory:")


def test_insert_and_get_problem_roundtrip():
    conn = make_conn()
    pid = db.insert_problem(
        conn, sgf="(;GM[1]SZ[19])", region="corner", region_coords="0,0,8,8",
        to_play="b", theme="attack", difficulty=2.5,
        analysis_json="{}", source_meta="{}",
    )
    got = db.get_problem(conn, pid)
    assert got is not None
    assert got["region"] == "corner"
    assert got["theme"] == "attack"
    assert db.get_problem(conn, 9999) is None


def test_list_problems_filters_by_theme_and_region():
    conn = make_conn()
    db.insert_problem(conn, sgf="(;)", region="corner", region_coords="0,0,8,8",
                      to_play="b", theme="attack", difficulty=1.0,
                      analysis_json="{}", source_meta="{}")
    db.insert_problem(conn, sgf="(;)", region="side", region_coords="6,0,12,5",
                      to_play="w", theme="defense", difficulty=1.0,
                      analysis_json="{}", source_meta="{}")
    assert len(db.list_problems(conn)) == 2
    assert len(db.list_problems(conn, theme="attack")) == 1
    assert len(db.list_problems(conn, region="side")) == 1


def test_session_and_moves_lifecycle():
    conn = make_conn()
    pid = db.insert_problem(conn, sgf="(;)", region="corner", region_coords="0,0,8,8",
                            to_play="b", theme="attack", difficulty=1.0,
                            analysis_json="{}", source_meta="{}")
    sid = db.insert_session(conn, pid)
    db.insert_move(conn, sid, move_number=1, move="Q16", player="user",
                   point_loss=0.4, analysis_json="{}")
    db.insert_move(conn, sid, move_number=2, move="R14", player="engine",
                   point_loss=0.0, analysis_json="{}")
    db.finish_session(conn, sid, total_loss=0.4, verdict="best")
    session = db.get_session(conn, sid)
    assert session["verdict"] == "best"
    moves = db.list_session_moves(conn, sid)
    assert [m["move"] for m in moves] == ["Q16", "R14"]


def test_insert_source_game_rejects_duplicates():
    conn = make_conn()
    first = db.insert_source_game(conn, source="ogs", external_id="g1", sgf="(;)")
    dup = db.insert_source_game(conn, source="ogs", external_id="g1", sgf="(;)")
    assert first is not None
    assert dup is None


def test_stats_by_theme_aggregates_finished_sessions():
    conn = make_conn()
    pid = db.insert_problem(conn, sgf="(;)", region="corner", region_coords="0,0,8,8",
                            to_play="b", theme="attack", difficulty=1.0,
                            analysis_json="{}", source_meta="{}")
    for verdict, loss in [("best", 0.5), ("bad", 5.0)]:
        sid = db.insert_session(conn, pid)
        db.finish_session(conn, sid, total_loss=loss, verdict=verdict)
    rows = db.stats_by_theme(conn)
    assert rows[0]["attempts"] == 2
    assert rows[0]["best_rate"] == 0.5
```

- [ ] **Step 2: 失敗を確認**

Run: `cd backend && python -m pytest tests/test_db.py -v`
Expected: FAIL(`app.db` 未定義)

- [ ] **Step 3: 実装**

`backend/app/db.py`:

```python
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


def list_problems(conn: sqlite3.Connection, *, theme: str | None = None,
                  region: str | None = None) -> list[dict]:
    query = "SELECT * FROM problems WHERE 1=1"
    params: list = []
    if theme is not None:
        query += " AND theme = ?"
        params.append(theme)
    if region is not None:
        query += " AND region = ?"
        params.append(region)
    query += " ORDER BY difficulty DESC, id"
    return [dict(r) for r in conn.execute(query, params).fetchall()]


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
```

- [ ] **Step 4: テストが通ることを確認**

Run: `cd backend && python -m pytest tests/test_db.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add backend/app/db.py backend/tests/test_db.py
git commit -m "feat: SQLiteスキーマとrepositoryを追加"
```

---

### Task 3: SGF 盤面ユーティリティ(座標変換・手順抽出・SGF 生成)

**Files:**
- Create: `backend/app/sgf/__init__.py`, `backend/app/sgf/board.py`
- Test: `backend/tests/test_sgf_board.py`

**Interfaces:**
- Produces:
  - `GTP_COLS = "ABCDEFGHJKLMNOPQRST"`(I を飛ばす 19 文字)
  - `gtp_from_rc(row: int, col: int) -> str`(row/col は 0-indexed、row 0 が下辺。例 (15, 15) → "Q16")
  - `rc_from_gtp(vertex: str) -> tuple[int, int]`(逆変換。"pass" は例外 ValueError)
  - `moves_from_sgf(sgf_text: str) -> list[tuple[str, str]]`([(color "b"/"w", vertex GTP or "pass"), ...]。パース失敗は ValueError)
  - `sgf_from_moves(moves: list[tuple[str, str]]) -> str`(19 路 SGF テキスト生成)

sgfmill の座標系は (row, col) で row 0 が下辺なので GTP の数字部分は `row + 1`。

- [ ] **Step 1: 失敗するテストを書く**

`backend/tests/test_sgf_board.py`:

```python
import pytest

from app.sgf.board import gtp_from_rc, rc_from_gtp, moves_from_sgf, sgf_from_moves


def test_gtp_from_rc_skips_letter_i():
    assert gtp_from_rc(0, 0) == "A1"
    assert gtp_from_rc(15, 15) == "Q16"
    assert gtp_from_rc(18, 18) == "T19"
    assert gtp_from_rc(0, 8) == "J1"  # I を飛ばす


def test_rc_from_gtp_roundtrip():
    for rc in [(0, 0), (15, 15), (3, 8), (18, 18)]:
        assert rc_from_gtp(gtp_from_rc(*rc)) == rc


def test_rc_from_gtp_rejects_pass():
    with pytest.raises(ValueError):
        rc_from_gtp("pass")


def test_moves_from_sgf_extracts_colors_and_vertices():
    sgf = "(;GM[1]FF[4]SZ[19];B[pd];W[dp];B[tt])"  # tt = pass (SZ<=19)
    moves = moves_from_sgf(sgf)
    assert moves[0] == ("b", "Q16")
    assert moves[1] == ("w", "D4")
    assert moves[2] == ("b", "pass")


def test_moves_from_sgf_rejects_broken_sgf():
    with pytest.raises(ValueError):
        moves_from_sgf("not an sgf")


def test_sgf_from_moves_roundtrip():
    moves = [("b", "Q16"), ("w", "D4"), ("b", "pass")]
    assert moves_from_sgf(sgf_from_moves(moves)) == moves
```

- [ ] **Step 2: 失敗を確認**

Run: `cd backend && python -m pytest tests/test_sgf_board.py -v`
Expected: FAIL(`app.sgf.board` 未定義)

- [ ] **Step 3: 実装**

`backend/app/sgf/__init__.py`: 空ファイル。

`backend/app/sgf/board.py`:

```python
"""SGF と GTP 座標のユーティリティ(sgfmill ラッパ)。"""
from sgfmill import sgf

from app.constants import BOARD_SIZE

GTP_COLS = "ABCDEFGHJKLMNOPQRST"


def gtp_from_rc(row: int, col: int) -> str:
    return f"{GTP_COLS[col]}{row + 1}"


def rc_from_gtp(vertex: str) -> tuple[int, int]:
    if not vertex or vertex.lower() == "pass":
        raise ValueError(f"not a board vertex: {vertex!r}")
    col = GTP_COLS.index(vertex[0].upper())
    row = int(vertex[1:]) - 1
    if not (0 <= row < BOARD_SIZE):
        raise ValueError(f"row out of range: {vertex!r}")
    return (row, col)


def moves_from_sgf(sgf_text: str) -> list[tuple[str, str]]:
    try:
        game = sgf.Sgf_game.from_string(sgf_text)
    except ValueError as exc:
        raise ValueError(f"invalid SGF: {exc}") from exc
    moves: list[tuple[str, str]] = []
    for node in game.get_main_sequence():
        color, point = node.get_move()
        if color is None:
            continue
        vertex = "pass" if point is None else gtp_from_rc(*point)
        moves.append((color, vertex))
    return moves


def sgf_from_moves(moves: list[tuple[str, str]]) -> str:
    game = sgf.Sgf_game(size=BOARD_SIZE)
    for color, vertex in moves:
        node = game.extend_main_sequence()
        point = None if vertex == "pass" else rc_from_gtp(vertex)
        node.set_move(color, point)
    return game.serialise().decode("utf-8")
```

- [ ] **Step 4: テストが通ることを確認**

Run: `cd backend && python -m pytest tests/test_sgf_board.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add backend/app/sgf/ backend/tests/test_sgf_board.py
git commit -m "feat: SGF/GTP座標ユーティリティを追加"
```

---

### Task 4: KataGo プロトコル(クエリ生成・応答パース、純関数)

**Files:**
- Create: `backend/app/katago/__init__.py`, `backend/app/katago/protocol.py`
- Test: `backend/tests/test_katago_protocol.py`

**Interfaces:**
- Consumes: なし(純関数のみ)
- Produces:
  - `MoveCandidate`(frozen dataclass: `move: str, score_lead: float, winrate: float, visits: int, pv: tuple[str, ...]`)
  - `Analysis`(frozen dataclass: `score_lead: float, winrate: float, candidates: tuple[MoveCandidate, ...], ownership: tuple[float, ...] | None`。score_lead/winrate は常に**黒番視点**)
  - `build_query(query_id: str, moves: list[tuple[str, str]], *, max_visits: int, include_ownership: bool = False, komi: float = 7.5) -> dict`
  - `parse_response(raw: dict) -> Analysis`(`error` キーがあれば `KatagoError` を送出)
  - `class KatagoError(Exception)`

- [ ] **Step 1: 失敗するテストを書く**

`backend/tests/test_katago_protocol.py`:

```python
import pytest

from app.katago.protocol import (Analysis, KatagoError, MoveCandidate,
                                 build_query, parse_response)


def test_build_query_shapes_analysis_request():
    query = build_query("q1", [("b", "Q16"), ("w", "D4")], max_visits=50,
                        include_ownership=True)
    assert query["id"] == "q1"
    assert query["moves"] == [["B", "Q16"], ["W", "D4"]]
    assert query["rules"] == "japanese"
    assert query["komi"] == 7.5
    assert query["boardXSize"] == 19 and query["boardYSize"] == 19
    assert query["maxVisits"] == 50
    assert query["includeOwnership"] is True


def test_parse_response_extracts_root_and_candidates():
    raw = {
        "id": "q1",
        "rootInfo": {"scoreLead": 3.2, "winrate": 0.61},
        "moveInfos": [
            {"move": "Q16", "scoreLead": 3.5, "winrate": 0.62,
             "visits": 30, "pv": ["Q16", "R14"]},
            {"move": "D4", "scoreLead": 1.0, "winrate": 0.55,
             "visits": 10, "pv": ["D4"]},
        ],
        "ownership": [0.1, -0.2],
    }
    analysis = parse_response(raw)
    assert analysis.score_lead == 3.2
    assert analysis.candidates[0] == MoveCandidate(
        move="Q16", score_lead=3.5, winrate=0.62, visits=30, pv=("Q16", "R14"))
    assert analysis.ownership == (0.1, -0.2)


def test_parse_response_without_ownership_sets_none():
    raw = {"id": "q", "rootInfo": {"scoreLead": 0.0, "winrate": 0.5},
           "moveInfos": []}
    assert parse_response(raw).ownership is None


def test_parse_response_raises_on_engine_error():
    with pytest.raises(KatagoError):
        parse_response({"id": "q", "error": "illegal move"})
```

- [ ] **Step 2: 失敗を確認**

Run: `cd backend && python -m pytest tests/test_katago_protocol.py -v`
Expected: FAIL(`app.katago.protocol` 未定義)

- [ ] **Step 3: 実装**

`backend/app/katago/__init__.py`: 空ファイル。

`backend/app/katago/protocol.py`:

```python
"""KataGo Analysis Engine の JSON プロトコル(純関数)。"""
from dataclasses import dataclass

from app.constants import BOARD_SIZE


class KatagoError(Exception):
    pass


@dataclass(frozen=True)
class MoveCandidate:
    move: str
    score_lead: float
    winrate: float
    visits: int
    pv: tuple[str, ...]


@dataclass(frozen=True)
class Analysis:
    score_lead: float
    winrate: float
    candidates: tuple[MoveCandidate, ...]
    ownership: tuple[float, ...] | None


def build_query(query_id: str, moves: list[tuple[str, str]], *,
                max_visits: int, include_ownership: bool = False,
                komi: float = 7.5) -> dict:
    return {
        "id": query_id,
        "moves": [[color.upper(), vertex] for color, vertex in moves],
        "initialStones": [],
        "rules": "japanese",
        "komi": komi,
        "boardXSize": BOARD_SIZE,
        "boardYSize": BOARD_SIZE,
        "maxVisits": max_visits,
        "includeOwnership": include_ownership,
    }


def parse_response(raw: dict) -> Analysis:
    if "error" in raw:
        raise KatagoError(str(raw["error"]))
    root = raw["rootInfo"]
    candidates = tuple(
        MoveCandidate(move=m["move"], score_lead=m["scoreLead"],
                      winrate=m["winrate"], visits=m["visits"],
                      pv=tuple(m.get("pv", [])))
        for m in raw.get("moveInfos", [])
    )
    ownership = raw.get("ownership")
    return Analysis(
        score_lead=root["scoreLead"], winrate=root["winrate"],
        candidates=candidates,
        ownership=tuple(ownership) if ownership is not None else None,
    )
```

- [ ] **Step 4: テストが通ることを確認**

Run: `cd backend && python -m pytest tests/test_katago_protocol.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add backend/app/katago/ backend/tests/test_katago_protocol.py
git commit -m "feat: KataGo解析プロトコルの生成・パースを追加"
```

---

### Task 5: KataGo エンジンサービス(サブプロセス管理・再起動・タイムアウト)

**Files:**
- Create: `backend/app/katago/engine.py`
- Test: `backend/tests/test_katago_engine.py`

**Interfaces:**
- Consumes: `build_query` / `parse_response` / `Analysis` / `KatagoError`(Task 4)
- Produces:
  - `class KatagoEngine`:
    - `__init__(self, popen_factory: Callable[[], subprocess.Popen], *, timeout_sec: float = 60.0)`(popen_factory 注入でテスト可能に。実運用は `KatagoEngine.from_command(["katago", "analysis", ...])`)
    - `from_command(cls, command: list[str], *, timeout_sec: float = 60.0) -> KatagoEngine`
    - `analyze(self, moves: list[tuple[str, str]], *, max_visits: int, include_ownership: bool = False) -> Analysis`(スレッドセーフ、`threading.Lock` で直列化=キュー処理)
    - `close(self) -> None`
  - プロセス死亡検知 → 自動再起動して 1 回だけリトライ。タイムアウトは `KatagoError("analysis timeout")`

- [ ] **Step 1: 失敗するテストを書く**

`backend/tests/test_katago_engine.py`:

```python
import json

import pytest

from app.katago.engine import KatagoEngine
from app.katago.protocol import KatagoError


class FakeStdin:
    def __init__(self, owner):
        self.owner = owner

    def write(self, line: str) -> None:
        query = json.loads(line)
        self.owner.received.append(query)
        self.owner.pending.append(self.owner.responder(query))

    def flush(self) -> None:
        pass


class FakeStdout:
    def __init__(self, owner):
        self.owner = owner

    def readline(self) -> str:
        if not self.owner.pending:
            return ""  # EOF = プロセス死亡を模擬
        return json.dumps(self.owner.pending.pop(0)) + "\n"


class FakeProc:
    """katago analysis の stdin/stdout を模擬。responder(query)->response。"""

    def __init__(self, responder):
        self.responder = responder
        self.received: list[dict] = []
        self.pending: list[dict] = []
        self.stdin = FakeStdin(self)
        self.stdout = FakeStdout(self)
        self.killed = False

    def poll(self):
        return 1 if self.killed else None

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return 0


def echo_responder(query: dict) -> dict:
    return {"id": query["id"],
            "rootInfo": {"scoreLead": 1.5, "winrate": 0.6},
            "moveInfos": [{"move": "Q16", "scoreLead": 1.5, "winrate": 0.6,
                           "visits": 10, "pv": ["Q16"]}]}


def test_analyze_returns_parsed_analysis():
    engine = KatagoEngine(lambda: FakeProc(echo_responder))
    analysis = engine.analyze([("b", "Q16")], max_visits=10)
    assert analysis.score_lead == 1.5
    assert analysis.candidates[0].move == "Q16"


def test_analyze_restarts_dead_process_and_retries():
    procs: list[FakeProc] = []

    def factory():
        proc = FakeProc(echo_responder)
        procs.append(proc)
        return proc

    engine = KatagoEngine(factory)
    engine.analyze([("b", "Q16")], max_visits=10)
    procs[0].kill()  # プロセス死亡を模擬
    analysis = engine.analyze([("w", "D4")], max_visits=10)
    assert len(procs) == 2  # 再起動された
    assert analysis.winrate == 0.6


def test_analyze_raises_katago_error_on_engine_error_response():
    def error_responder(query: dict) -> dict:
        return {"id": query["id"], "error": "illegal move"}

    engine = KatagoEngine(lambda: FakeProc(error_responder))
    with pytest.raises(KatagoError):
        engine.analyze([("b", "Z99")], max_visits=10)
```

- [ ] **Step 2: 失敗を確認**

Run: `cd backend && python -m pytest tests/test_katago_engine.py -v`
Expected: FAIL(`app.katago.engine` 未定義)

- [ ] **Step 3: 実装**

`backend/app/katago/engine.py`:

```python
"""KataGo Analysis Engine のサブプロセス管理。"""
import itertools
import json
import logging
import subprocess
import threading
from typing import Callable

from app.katago.protocol import Analysis, KatagoError, build_query, parse_response

logger = logging.getLogger(__name__)


class KatagoEngine:
    def __init__(self, popen_factory: Callable[[], subprocess.Popen], *,
                 timeout_sec: float = 60.0) -> None:
        self._popen_factory = popen_factory
        self._timeout_sec = timeout_sec
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._ids = itertools.count(1)

    @classmethod
    def from_command(cls, command: list[str], *,
                     timeout_sec: float = 60.0) -> "KatagoEngine":
        def factory() -> subprocess.Popen:
            return subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, bufsize=1,
            )
        return cls(factory, timeout_sec=timeout_sec)

    def _ensure_proc(self) -> subprocess.Popen:
        if self._proc is None or self._proc.poll() is not None:
            logger.info("starting katago process")
            self._proc = self._popen_factory()
        return self._proc

    def _query_once(self, query: dict) -> dict:
        proc = self._ensure_proc()
        proc.stdin.write(json.dumps(query) + "\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        if not line:
            raise BrokenPipeError("katago process closed stdout")
        return json.loads(line)

    def analyze(self, moves: list[tuple[str, str]], *, max_visits: int,
                include_ownership: bool = False) -> Analysis:
        query = build_query(f"q{next(self._ids)}", moves,
                            max_visits=max_visits,
                            include_ownership=include_ownership)
        with self._lock:
            try:
                raw = self._query_once(query)
            except (BrokenPipeError, OSError, json.JSONDecodeError) as exc:
                logger.warning("katago query failed (%s); restarting", exc)
                self._restart()
                raw = self._query_once(query)
        return parse_response(raw)

    def _restart(self) -> None:
        if self._proc is not None:
            try:
                self._proc.kill()
            except OSError:
                pass
        self._proc = None

    def close(self) -> None:
        with self._lock:
            self._restart()
```

注: タイムアウトは Docker 実行時に `katago analysis` 側の `maxTime` 設定と uvicorn ワーカーのリクエストタイムアウトで担保する(readline ブロッキングに対するスレッドタイマーは複雑化するため YAGNI。`timeout_sec` は from_command で保持だけしておき、実測で問題が出たら実装)。

- [ ] **Step 4: テストが通ることを確認**

Run: `cd backend && python -m pytest tests/test_katago_engine.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add backend/app/katago/engine.py backend/tests/test_katago_engine.py
git commit -m "feat: KataGoサブプロセス管理と自動再起動を追加"
```

---

### Task 6: 公開棋譜フェッチャー(OGS API)

**Files:**
- Create: `backend/app/sgf/fetcher.py`
- Test: `backend/tests/test_fetcher.py`

**Interfaces:**
- Consumes: `db.insert_source_game`(Task 2)
- Produces:
  - `fetch_strong_game_ids(client: httpx.Client, *, limit: int) -> list[int]`(OGS REST `GET https://online-go.com/api/v1/games/?width=19&height=19&ranked=true&ordering=-ended&page_size=...` を叩き、両対局者が 7 段格 (rank >= 37) 以上のゲーム id を返す)
  - `fetch_game_sgf(client: httpx.Client, game_id: int) -> str`(`GET https://online-go.com/api/v1/games/{id}/sgf/`)
  - `fetch_and_store(conn, client, *, limit: int) -> int`(取得して source_games に保存、重複スキップ、失敗はログしてスキップ、保存件数を返す)

OGS の rank は数値(30=1d, 36=7d)。`players.black.ranking` / `players.white.ranking` を参照。API 失敗時は `httpx.HTTPError` を握って続行。

- [ ] **Step 1: 失敗するテストを書く**

`backend/tests/test_fetcher.py`:

```python
import httpx

from app import db
from app.sgf import fetcher

GAMES_PAGE = {
    "results": [
        {"id": 101, "players": {"black": {"ranking": 38},
                                "white": {"ranking": 37}}},
        {"id": 102, "players": {"black": {"ranking": 30},
                                "white": {"ranking": 38}}},  # 弱い方が除外基準
    ]
}


def make_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler),
                        base_url="https://online-go.com")


def test_fetch_strong_game_ids_filters_by_rank():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/games/"
        return httpx.Response(200, json=GAMES_PAGE)

    client = make_client(handler)
    ids = fetcher.fetch_strong_game_ids(client, limit=10)
    assert ids == [101]


def test_fetch_and_store_saves_sgf_and_skips_failures():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/games/":
            return httpx.Response(200, json=GAMES_PAGE)
        if request.url.path == "/api/v1/games/101/sgf/":
            return httpx.Response(200, text="(;GM[1]SZ[19];B[pd])")
        return httpx.Response(404)

    conn = db.get_conn(":memory:")
    client = make_client(handler)
    stored = fetcher.fetch_and_store(conn, client, limit=10)
    assert stored == 1
    games = db.list_source_games(conn)
    assert games[0]["external_id"] == "101"
    # 再実行しても重複保存しない
    assert fetcher.fetch_and_store(conn, client, limit=10) == 0
```

- [ ] **Step 2: 失敗を確認**

Run: `cd backend && python -m pytest tests/test_fetcher.py -v`
Expected: FAIL(`app.sgf.fetcher` 未定義)

- [ ] **Step 3: 実装**

`backend/app/sgf/fetcher.py`:

```python
"""OGS 公開 API から高段者の 19 路対局 SGF を取得する。"""
import logging
import sqlite3

import httpx

from app import db

logger = logging.getLogger(__name__)

MIN_RANKING = 37  # OGS ranking 37 = 8d 相当。高段者対局のみ採用
_PAGE_SIZE = 50


def fetch_strong_game_ids(client: httpx.Client, *, limit: int) -> list[int]:
    res = client.get("/api/v1/games/", params={
        "width": 19, "height": 19, "ranked": "true",
        "ordering": "-ended", "page_size": _PAGE_SIZE,
    })
    res.raise_for_status()
    ids: list[int] = []
    for game in res.json().get("results", []):
        players = game.get("players", {})
        rankings = [players.get(side, {}).get("ranking") or 0
                    for side in ("black", "white")]
        if min(rankings) >= MIN_RANKING:
            ids.append(game["id"])
        if len(ids) >= limit:
            break
    return ids


def fetch_game_sgf(client: httpx.Client, game_id: int) -> str:
    res = client.get(f"/api/v1/games/{game_id}/sgf/")
    res.raise_for_status()
    return res.text


def fetch_and_store(conn: sqlite3.Connection, client: httpx.Client, *,
                    limit: int) -> int:
    try:
        game_ids = fetch_strong_game_ids(client, limit=limit)
    except httpx.HTTPError as exc:
        logger.warning("failed to list games: %s", exc)
        return 0
    stored = 0
    for game_id in game_ids:
        try:
            sgf_text = fetch_game_sgf(client, game_id)
        except httpx.HTTPError as exc:
            logger.warning("failed to fetch game %s: %s", game_id, exc)
            continue
        if db.insert_source_game(conn, source="ogs",
                                 external_id=str(game_id),
                                 sgf=sgf_text) is not None:
            stored += 1
    return stored
```

- [ ] **Step 4: テストが通ることを確認**

Run: `cd backend && python -m pytest tests/test_fetcher.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add backend/app/sgf/fetcher.py backend/tests/test_fetcher.py
git commit -m "feat: OGS公開棋譜フェッチャーを追加"
```

---

### Task 7: 戦闘局面抽出 + 局所パターンハッシュ

**Files:**
- Create: `backend/app/problems/__init__.py`, `backend/app/problems/extractor.py`, `backend/app/problems/pattern.py`
- Test: `backend/tests/test_extractor.py`, `backend/tests/test_pattern.py`

**Interfaces:**
- Consumes: `rc_from_gtp`(Task 3)
- Produces(extractor.py):
  - `Region`(frozen dataclass: `name: str, kind: str, rect: tuple[int, int, int, int]`。rect は `(c0, r0, c1, r1)` inclusive)
  - `REGIONS: tuple[Region, ...]`(隅 4 つ 9×9: `corner_ll (0,0,8,8)`, `corner_lr (10,0,18,8)`, `corner_ul (0,10,8,18)`, `corner_ur (10,10,18,18)`; 辺 4 つ: `side_bottom (6,0,12,5)`, `side_top (6,13,12,18)`, `side_left (0,6,5,12)`, `side_right (13,6,18,12)`)
  - `FightWindow`(frozen dataclass: `start_index: int, region: Region`)
  - `find_fight_windows(moves: list[tuple[str, str]]) -> list[FightWindow]`(手 20〜120 の範囲で、連続 8 手中 6 手以上が同一領域に集中する箇所を検出。ヒット後は 8 手スキップして重複回避)
  - `stones_at(moves: list[tuple[str, str]]) -> dict[tuple[int, int], str]`(sgfmill.boards.Board で取り込み再現した盤上の石。key=(row, col), value="b"/"w")
  - 定数: `FIGHT_WINDOW = 8`, `FIGHT_MIN_IN_REGION = 6`, `MIN_MOVE_INDEX = 20`, `MAX_MOVE_INDEX = 120`
- Produces(pattern.py):
  - `pattern_key(stones: dict[tuple[int, int], str], region: Region, to_play: str) -> str`(領域内の石を「辺/隅からの相対座標」に正規化 + 隅は対角対称の min + 手番が白なら色反転して常に黒番視点。同じ形なら盤上のどの隅/辺でも同じキーになる決定的文字列)

- [ ] **Step 1: 失敗するテストを書く(pattern)**

`backend/tests/test_pattern.py`:

```python
from app.problems.extractor import REGIONS
from app.problems.pattern import pattern_key


def region(name: str):
    return next(r for r in REGIONS if r.name == name)


def test_same_shape_in_different_corners_has_same_key():
    # 左下隅の小目+カカリ (row, col)
    stones_ll = {(2, 3): "b", (3, 5): "w"}
    # 右下隅に左右鏡映した同じ形: col -> 18 - col
    stones_lr = {(2, 15): "b", (3, 13): "w"}
    key_ll = pattern_key(stones_ll, region("corner_ll"), to_play="b")
    key_lr = pattern_key(stones_lr, region("corner_lr"), to_play="b")
    assert key_ll == key_lr


def test_different_shapes_have_different_keys():
    a = pattern_key({(2, 3): "b"}, region("corner_ll"), to_play="b")
    b = pattern_key({(3, 3): "b", (2, 2): "w"}, region("corner_ll"), to_play="b")
    assert a != b


def test_white_to_play_normalizes_colors():
    # 黒番で黒石がある形 == 白番で白石がある形(視点正規化)
    key_b = pattern_key({(2, 3): "b"}, region("corner_ll"), to_play="b")
    key_w = pattern_key({(2, 3): "w"}, region("corner_ll"), to_play="w")
    assert key_b == key_w


def test_stones_outside_region_are_ignored():
    inside_only = pattern_key({(2, 3): "b"}, region("corner_ll"), to_play="b")
    with_outside = pattern_key({(2, 3): "b", (15, 15): "w"},
                               region("corner_ll"), to_play="b")
    assert inside_only == with_outside
```

- [ ] **Step 2: 失敗するテストを書く(extractor)**

`backend/tests/test_extractor.py`:

```python
from app.problems.extractor import (FIGHT_WINDOW, MIN_MOVE_INDEX, REGIONS,
                                    find_fight_windows, stones_at)
from app.sgf.board import gtp_from_rc


def alternating(vertices: list[str]) -> list[tuple[str, str]]:
    return [("b" if i % 2 == 0 else "w", v) for i, v in enumerate(vertices)]


def scattered_opening(n: int) -> list[str]:
    # どの領域にも属さない中央部 (9±1, 9±1) を巡回して n 手生成
    center = [(9, 9), (9, 10), (10, 9), (10, 10)]
    return [gtp_from_rc(*center[i % 4]) for i in range(n)]  # 重複可(テスト用に領域外である事だけが重要)


def corner_fight(n: int) -> list[str]:
    # 左下隅 9x9 内の n 手
    cells = [(2, 2), (2, 3), (3, 2), (3, 3), (4, 2), (2, 4), (4, 4), (5, 3)]
    return [gtp_from_rc(*cells[i % len(cells)]) for i in range(n)]


def test_find_fight_windows_detects_corner_fight():
    moves = alternating(scattered_opening(MIN_MOVE_INDEX) + corner_fight(8))
    windows = find_fight_windows(moves)
    assert len(windows) == 1
    assert windows[0].start_index == MIN_MOVE_INDEX
    assert windows[0].region.name == "corner_ll"


def test_find_fight_windows_ignores_scattered_play():
    moves = alternating(scattered_opening(40))
    assert find_fight_windows(moves) == []


def test_find_fight_windows_skips_overlapping_hits():
    moves = alternating(scattered_opening(MIN_MOVE_INDEX) + corner_fight(16))
    windows = find_fight_windows(moves)
    starts = [w.start_index for w in windows]
    assert starts == [MIN_MOVE_INDEX, MIN_MOVE_INDEX + FIGHT_WINDOW]


def test_stones_at_replays_captures():
    # 白一子 (0,1) を黒が (0,0),(1,1),(0,2) で囲んで取る
    moves = [("w", gtp_from_rc(0, 1)), ("b", gtp_from_rc(0, 0)),
             ("w", gtp_from_rc(9, 9)), ("b", gtp_from_rc(1, 1)),
             ("w", gtp_from_rc(9, 10)), ("b", gtp_from_rc(0, 2))]
    stones = stones_at(moves)
    assert (0, 1) not in stones  # 取られている
    assert stones[(0, 0)] == "b"
```

- [ ] **Step 3: 失敗を確認**

Run: `cd backend && python -m pytest tests/test_pattern.py tests/test_extractor.py -v`
Expected: FAIL(モジュール未定義)

- [ ] **Step 4: 実装**

`backend/app/problems/__init__.py`: 空ファイル。

`backend/app/problems/extractor.py`:

```python
"""実戦棋譜から隅・辺の戦闘局面を抽出する。"""
from dataclasses import dataclass

from sgfmill import boards

from app.constants import BOARD_SIZE
from app.sgf.board import rc_from_gtp

FIGHT_WINDOW = 8         # この連続手数の窓で判定
FIGHT_MIN_IN_REGION = 6  # 窓内でこの手数以上が同一領域なら「戦い」
MIN_MOVE_INDEX = 20      # 序盤の定石進行は出題対象外
MAX_MOVE_INDEX = 120     # 中盤まで


@dataclass(frozen=True)
class Region:
    name: str
    kind: str  # "corner" | "side"
    rect: tuple[int, int, int, int]  # (c0, r0, c1, r1) inclusive

    def contains(self, row: int, col: int) -> bool:
        c0, r0, c1, r1 = self.rect
        return r0 <= row <= r1 and c0 <= col <= c1


REGIONS: tuple[Region, ...] = (
    Region("corner_ll", "corner", (0, 0, 8, 8)),
    Region("corner_lr", "corner", (10, 0, 18, 8)),
    Region("corner_ul", "corner", (0, 10, 8, 18)),
    Region("corner_ur", "corner", (10, 10, 18, 18)),
    Region("side_bottom", "side", (6, 0, 12, 5)),
    Region("side_top", "side", (6, 13, 12, 18)),
    Region("side_left", "side", (0, 6, 5, 12)),
    Region("side_right", "side", (13, 6, 18, 12)),
)


@dataclass(frozen=True)
class FightWindow:
    start_index: int
    region: Region


def _region_hit(moves: list[tuple[str, str]], start: int) -> Region | None:
    window = moves[start:start + FIGHT_WINDOW]
    if len(window) < FIGHT_WINDOW:
        return None
    for region in REGIONS:
        count = 0
        for _, vertex in window:
            if vertex == "pass":
                continue
            if region.contains(*rc_from_gtp(vertex)):
                count += 1
        if count >= FIGHT_MIN_IN_REGION:
            return region
    return None


def find_fight_windows(moves: list[tuple[str, str]]) -> list[FightWindow]:
    windows: list[FightWindow] = []
    index = MIN_MOVE_INDEX
    last = min(len(moves), MAX_MOVE_INDEX) - FIGHT_WINDOW
    while index <= last:
        region = _region_hit(moves, index)
        if region is None:
            index += 1
            continue
        windows.append(FightWindow(start_index=index, region=region))
        index += FIGHT_WINDOW
    return windows


def stones_at(moves: list[tuple[str, str]]) -> dict[tuple[int, int], str]:
    board = boards.Board(BOARD_SIZE)
    for color, vertex in moves:
        if vertex == "pass":
            continue
        row, col = rc_from_gtp(vertex)
        board.play(row, col, color)
    stones: dict[tuple[int, int], str] = {}
    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            color = board.get(row, col)
            if color is not None:
                stones[(row, col)] = color
    return stones
```

`backend/app/problems/pattern.py`:

```python
"""局所パターンの正規化ハッシュ。同型の隅/辺の形は同じキーになる。"""
from app.problems.extractor import Region


def _normalize(row: int, col: int, region: Region) -> tuple[int, int]:
    """(辺・隅からの距離1, 距離2) に変換して盤上の位置差を消す。"""
    c0, r0, c1, r1 = region.rect
    if region.name == "corner_ll":
        return (row - r0, col - c0)
    if region.name == "corner_lr":
        return (row - r0, c1 - col)
    if region.name == "corner_ul":
        return (r1 - row, col - c0)
    if region.name == "corner_ur":
        return (r1 - row, c1 - col)
    if region.name == "side_bottom":
        return (row - r0, col - c0)
    if region.name == "side_top":
        return (r1 - row, col - c0)
    if region.name == "side_left":
        return (col - c0, row - r0)
    return (c1 - col, row - r0)  # side_right


def _flip_color(color: str) -> str:
    return "w" if color == "b" else "b"


def pattern_key(stones: dict[tuple[int, int], str], region: Region,
                to_play: str) -> str:
    cells = []
    for (row, col), color in stones.items():
        if not region.contains(row, col):
            continue
        norm_color = color if to_play == "b" else _flip_color(color)
        cells.append((*_normalize(row, col, region), norm_color))
    base = tuple(sorted(cells))
    if region.kind == "corner":
        mirrored = tuple(sorted((b, a, color) for a, b, color in base))
        base = min(base, mirrored)  # 対角対称を同一視
    body = ";".join(f"{a},{b},{color}" for a, b, color in base)
    return f"{region.kind}:{body}"
```

- [ ] **Step 5: テストが通ることを確認**

Run: `cd backend && python -m pytest tests/test_pattern.py tests/test_extractor.py -v`
Expected: 8 passed

- [ ] **Step 6: Commit**

```bash
git add backend/app/problems/ backend/tests/test_pattern.py backend/tests/test_extractor.py
git commit -m "feat: 戦闘局面抽出と局所パターンハッシュを追加"
```

---

### Task 8: 問題生成パイプライン(頻度クラスタリング + 事前解析 + 保存)

**Files:**
- Create: `backend/app/problems/generator.py`
- Test: `backend/tests/test_generator.py`

**Interfaces:**
- Consumes: `db.*`(Task 2)、`moves_from_sgf`/`sgf_from_moves`(Task 3)、`KatagoEngine.analyze`(Task 5、テストではスタブ)、`find_fight_windows`/`stones_at`(Task 7)、`pattern_key`(Task 7)
- Produces:
  - `Candidate`(frozen dataclass: `moves: tuple[tuple[str, str], ...], window: FightWindow, key: str, to_play: str, source_meta: str`)
  - `collect_candidates(games: list[dict]) -> list[Candidate]`(source_games 行のリストから全候補を列挙。SGF パース失敗はログしてスキップ)
  - `select_frequent(candidates: list[Candidate], *, max_problems: int, min_frequency: int = 2) -> list[Candidate]`(pattern key ごとにグループ化し出現数 min_frequency 以上のグループを頻度降順で採用、各グループ代表 1 件)
  - `generate_problems(conn, engine, *, max_problems: int, visits: int = 100, min_frequency: int = 2) -> int`(全パイプライン実行。保存した問題数を返す)
  - テーマ判定 `infer_theme(stones, region, to_play) -> str`: 領域内の相手石が自分の石より多ければ `"attack"`、そうでなければ `"defense"`
  - 難易度 `difficulty_from(analysis) -> float`: 最善手と次善手の scoreLead 差(候補 1 つなら 5.0)

- [ ] **Step 1: 失敗するテストを書く**

`backend/tests/test_generator.py`:

```python
import json

from app import db
from app.katago.protocol import Analysis, MoveCandidate
from app.problems import generator
from app.problems.extractor import MIN_MOVE_INDEX
from app.sgf.board import gtp_from_rc, sgf_from_moves


class StubEngine:
    def __init__(self):
        self.calls = 0

    def analyze(self, moves, *, max_visits, include_ownership=False):
        self.calls += 1
        return Analysis(
            score_lead=2.0, winrate=0.6,
            candidates=(
                MoveCandidate("C3", 2.0, 0.6, 50, ("C3", "D3")),
                MoveCandidate("D5", -0.5, 0.5, 20, ("D5",)),
            ),
            ownership=None,
        )


def fight_game(shift: int = 0) -> str:
    center = [(9, 9), (9, 10), (10, 9), (10, 10)]
    opening = [gtp_from_rc(*center[i % 4]) for i in range(MIN_MOVE_INDEX)]
    cells = [(2, 2), (2, 3), (3, 2), (3, 3), (4, 2), (2, 4), (4, 4), (5, 3)]
    fight = [gtp_from_rc(r, c + shift) for r, c in cells]
    vertices = opening + fight
    moves = [("b" if i % 2 == 0 else "w", v) for i, v in enumerate(vertices)]
    return sgf_from_moves(moves)


def test_select_frequent_requires_min_frequency():
    games = [
        {"id": 1, "source": "ogs", "external_id": "1", "sgf": fight_game(0)},
        {"id": 2, "source": "ogs", "external_id": "2", "sgf": fight_game(0)},
        {"id": 3, "source": "ogs", "external_id": "3", "sgf": fight_game(1)},
    ]
    candidates = generator.collect_candidates(games)
    assert len(candidates) == 3
    picked = generator.select_frequent(candidates, max_problems=5,
                                       min_frequency=2)
    assert len(picked) == 1  # shift=0 の形が 2 回出現、shift=1 は 1 回で落選


def test_collect_candidates_skips_broken_sgf():
    games = [{"id": 1, "source": "ogs", "external_id": "1", "sgf": "broken"}]
    assert generator.collect_candidates(games) == []


def test_generate_problems_analyzes_and_stores():
    conn = db.get_conn(":memory:")
    for ext_id in ["1", "2"]:
        db.insert_source_game(conn, source="ogs", external_id=ext_id,
                              sgf=fight_game(0))
    engine = StubEngine()
    stored = generator.generate_problems(conn, engine, max_problems=5)
    assert stored == 1
    problems = db.list_problems(conn)
    assert problems[0]["region"] == "corner"
    analysis = json.loads(problems[0]["analysis_json"])
    assert analysis["candidates"][0]["move"] == "C3"
    assert problems[0]["difficulty"] == 2.5  # 2.0 - (-0.5)


def test_infer_theme_attack_when_opponent_stones_dominate():
    from app.problems.extractor import REGIONS
    region = next(r for r in REGIONS if r.name == "corner_ll")
    stones = {(2, 2): "w", (3, 3): "w", (5, 5): "b"}
    assert generator.infer_theme(stones, region, to_play="b") == "attack"
    assert generator.infer_theme(stones, region, to_play="w") == "defense"
```

- [ ] **Step 2: 失敗を確認**

Run: `cd backend && python -m pytest tests/test_generator.py -v`
Expected: FAIL(`app.problems.generator` 未定義)

- [ ] **Step 3: 実装**

`backend/app/problems/generator.py`:

```python
"""公開棋譜から問題を自動生成するパイプライン。"""
import json
import logging
import sqlite3
from collections import defaultdict
from dataclasses import dataclass

from app import db
from app.katago.protocol import Analysis
from app.problems.extractor import FightWindow, find_fight_windows, stones_at
from app.problems.pattern import pattern_key
from app.sgf.board import moves_from_sgf, sgf_from_moves

logger = logging.getLogger(__name__)

_SINGLE_CANDIDATE_DIFFICULTY = 5.0


@dataclass(frozen=True)
class Candidate:
    moves: tuple[tuple[str, str], ...]
    window: FightWindow
    key: str
    to_play: str
    source_meta: str


def collect_candidates(games: list[dict]) -> list[Candidate]:
    candidates: list[Candidate] = []
    for game in games:
        try:
            moves = moves_from_sgf(game["sgf"])
        except ValueError as exc:
            logger.warning("skip game %s: %s", game.get("external_id"), exc)
            continue
        for window in find_fight_windows(moves):
            prefix = tuple(moves[:window.start_index])
            to_play = moves[window.start_index][0]
            key = pattern_key(stones_at(list(prefix)), window.region, to_play)
            meta = json.dumps({"source": game["source"],
                               "external_id": game["external_id"],
                               "move_number": window.start_index})
            candidates.append(Candidate(moves=prefix, window=window, key=key,
                                        to_play=to_play, source_meta=meta))
    return candidates


def select_frequent(candidates: list[Candidate], *, max_problems: int,
                    min_frequency: int = 2) -> list[Candidate]:
    groups: dict[str, list[Candidate]] = defaultdict(list)
    for candidate in candidates:
        groups[candidate.key].append(candidate)
    frequent = [(len(group), group[0]) for group in groups.values()
                if len(group) >= min_frequency]
    frequent.sort(key=lambda pair: -pair[0])
    return [candidate for _, candidate in frequent[:max_problems]]


def infer_theme(stones: dict[tuple[int, int], str], region,
                to_play: str) -> str:
    own = opponent = 0
    for (row, col), color in stones.items():
        if not region.contains(row, col):
            continue
        if color == to_play:
            own += 1
        else:
            opponent += 1
    return "attack" if opponent > own else "defense"


def difficulty_from(analysis: Analysis) -> float:
    if len(analysis.candidates) < 2:
        return _SINGLE_CANDIDATE_DIFFICULTY
    return analysis.candidates[0].score_lead - analysis.candidates[1].score_lead


def _analysis_to_json(analysis: Analysis) -> str:
    return json.dumps({
        "score_lead": analysis.score_lead,
        "winrate": analysis.winrate,
        "candidates": [
            {"move": c.move, "score_lead": c.score_lead,
             "winrate": c.winrate, "visits": c.visits, "pv": list(c.pv)}
            for c in analysis.candidates
        ],
    })


def generate_problems(conn: sqlite3.Connection, engine, *, max_problems: int,
                      visits: int = 100, min_frequency: int = 2) -> int:
    games = db.list_source_games(conn)
    candidates = collect_candidates(games)
    picked = select_frequent(candidates, max_problems=max_problems,
                             min_frequency=min_frequency)
    stored = 0
    for candidate in picked:
        moves = list(candidate.moves)
        to_play = candidate.to_play
        analysis = engine.analyze(moves, max_visits=visits)
        region = candidate.window.region
        theme = infer_theme(stones_at(moves), region, to_play)
        db.insert_problem(
            conn, sgf=sgf_from_moves(moves), region=region.kind,
            region_coords=",".join(map(str, region.rect)), to_play=to_play,
            theme=theme, difficulty=difficulty_from(analysis),
            analysis_json=_analysis_to_json(analysis),
            source_meta=candidate.source_meta,
        )
        stored += 1
    return stored
```

- [ ] **Step 4: テストが通ることを確認**

Run: `cd backend && python -m pytest tests/test_generator.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add backend/app/problems/generator.py backend/tests/test_generator.py
git commit -m "feat: 頻度クラスタリング付き問題生成パイプラインを追加"
```

---

### Task 9: 判定ロジック + 攻防セッションサービス

**Files:**
- Create: `backend/app/sessions/__init__.py`, `backend/app/sessions/judge.py`, `backend/app/sessions/service.py`
- Test: `backend/tests/test_judge.py`, `backend/tests/test_session_service.py`

**Interfaces:**
- Consumes: `db.*`(Task 2)、`moves_from_sgf`(Task 3)、`Analysis`(Task 4)、`stones_at`/`rc_from_gtp`(Task 3/7)
- Produces(judge.py):
  - `verdict_for_loss(total_loss: float) -> str`(constants の閾値で `"best"|"ok"|"bad"`)
  - `point_loss(before_score_lead: float, after_score_lead: float, mover: str) -> float`(scoreLead は常に黒視点。黒の着手なら `before - after`、白なら `after - before`。負値は 0 に切り上げ)
- Produces(service.py):
  - `MAX_PLIES = 16`(ユーザー+エンジン合計。超えたら終了)
  - `SETTLED_THRESHOLD = 0.1`(領域内 ownership の平均変化量がこれ未満なら決着とみなす)
  - `class PracticeService`:
    - `__init__(self, conn, engine, *, visits: int = 50)`
    - `start(self, problem_id: int) -> dict` → `{"session_id", "problem": {"id", "sgf", "to_play", "region", "region_coords", "theme", "difficulty"}}`。problem 不在は `KeyError`
    - `play_move(self, session_id: int, vertex: str) -> dict` → `{"user_move": {"move", "point_loss", "verdict"}, "engine_move": str | None, "score_lead": float, "finished": bool, "result": {"total_loss", "verdict"} | None}`。session 不在は `KeyError`、着手不能(占有点・盤外)は `ValueError`
  - 進行: 現局面(問題手順+セッション手順)を再構成 → ユーザー着手後を解析(ownership 付き)→ 目数損記録 → エンジンが最上位候補で応手 → 応手後も解析して記録。終了条件: 合計 `MAX_PLIES` 到達、またはユーザー着手前後で領域内 ownership が安定(`SETTLED_THRESHOLD` 未満)
  - 「着手前」の scoreLead は直前に保存した解析スナップショット(初手はproblem の `analysis_json`)から取る

- [ ] **Step 1: 失敗するテストを書く(judge)**

`backend/tests/test_judge.py`:

```python
from app.sessions.judge import point_loss, verdict_for_loss


def test_verdict_thresholds():
    assert verdict_for_loss(0.9) == "best"
    assert verdict_for_loss(1.0) == "ok"
    assert verdict_for_loss(2.9) == "ok"
    assert verdict_for_loss(3.0) == "bad"


def test_point_loss_black_mover():
    # 黒視点 scoreLead が 2.0 → 0.5 に下がった = 黒が 1.5 目損
    assert point_loss(2.0, 0.5, "b") == 1.5


def test_point_loss_white_mover():
    # 黒視点 scoreLead が -1.0 → 1.0 に上がった = 白が 2.0 目損
    assert point_loss(-1.0, 1.0, "w") == 2.0


def test_point_loss_clamps_negative_to_zero():
    assert point_loss(1.0, 2.0, "b") == 0.0  # 良くなった場合は損 0
```

- [ ] **Step 2: 失敗するテストを書く(service)**

`backend/tests/test_session_service.py`:

```python
import json

from app import db
from app.katago.protocol import Analysis, MoveCandidate
from app.sessions.service import MAX_PLIES, PracticeService
from app.sgf.board import sgf_from_moves

FLAT_OWNERSHIP = tuple([0.0] * 361)


def make_analysis(score_lead: float, best: str,
                  ownership=FLAT_OWNERSHIP) -> Analysis:
    return Analysis(
        score_lead=score_lead, winrate=0.5,
        candidates=(MoveCandidate(best, score_lead, 0.5, 50, (best,)),),
        ownership=ownership,
    )


class ScriptedEngine:
    """analyze 呼び出しごとに用意した Analysis を順番に返す。"""

    def __init__(self, script: list[Analysis]):
        self.script = list(script)
        self.calls: list[list] = []

    def analyze(self, moves, *, max_visits, include_ownership=False):
        self.calls.append(list(moves))
        return self.script.pop(0)


def make_problem(conn) -> int:
    sgf = sgf_from_moves([("b", "Q16"), ("w", "D4")])
    return db.insert_problem(
        conn, sgf=sgf, region="corner", region_coords="0,0,8,8", to_play="b",
        theme="attack", difficulty=2.0,
        analysis_json=json.dumps({"score_lead": 2.0, "winrate": 0.6,
                                  "candidates": []}),
        source_meta="{}")


def test_start_creates_session_with_problem_payload():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    service = PracticeService(conn, ScriptedEngine([]))
    started = service.start(pid)
    assert started["problem"]["id"] == pid
    assert db.get_session(conn, started["session_id"]) is not None


def test_play_move_records_loss_and_engine_reply():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    # ユーザー着手後: 黒視点 1.2(事前 2.0 から 0.8 目損)→ エンジン D5 応手後 1.1
    engine = ScriptedEngine([make_analysis(1.2, "D5"),
                             make_analysis(1.1, "C3")])
    service = PracticeService(conn, engine)
    sid = service.start(pid)["session_id"]
    result = service.play_move(sid, "C3")
    assert abs(result["user_move"]["point_loss"] - 0.8) < 1e-6
    assert result["user_move"]["verdict"] == "best"
    assert result["engine_move"] == "D5"
    assert result["finished"] is False
    moves = db.list_session_moves(conn, sid)
    assert [(m["player"], m["move"]) for m in moves] == [
        ("user", "C3"), ("engine", "D5")]


def test_play_move_rejects_occupied_vertex():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    service = PracticeService(conn, ScriptedEngine([]))
    sid = service.start(pid)["session_id"]
    try:
        service.play_move(sid, "Q16")  # 問題手順で既に占有
        assert False, "should raise"
    except ValueError:
        pass


def test_session_finishes_at_max_plies_with_verdict():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    # 各 play_move で解析 2 回(ユーザー後+エンジン後)。損は毎回 0
    script = [make_analysis(2.0, f"A{i + 1}") for i in range(MAX_PLIES)]
    service = PracticeService(conn, ScriptedEngine(script))
    sid = service.start(pid)["session_id"]
    cells = ["C3", "C4", "C5", "C6", "C7", "C8", "E3", "E4"]
    last = None
    for vertex in cells[:MAX_PLIES // 2]:
        last = service.play_move(sid, vertex)
    assert last["finished"] is True
    assert last["result"]["verdict"] == "best"
    assert db.get_session(conn, sid)["finished_at"] is not None
```

- [ ] **Step 3: 失敗を確認**

Run: `cd backend && python -m pytest tests/test_judge.py tests/test_session_service.py -v`
Expected: FAIL(モジュール未定義)

- [ ] **Step 4: 実装**

`backend/app/sessions/__init__.py`: 空ファイル。

`backend/app/sessions/judge.py`:

```python
"""目数損の計算と判定(純関数)。"""
from app.constants import JUDGE_BEST_THRESHOLD, JUDGE_OK_THRESHOLD


def verdict_for_loss(total_loss: float) -> str:
    if total_loss < JUDGE_BEST_THRESHOLD:
        return "best"
    if total_loss < JUDGE_OK_THRESHOLD:
        return "ok"
    return "bad"


def point_loss(before_score_lead: float, after_score_lead: float,
               mover: str) -> float:
    delta = (before_score_lead - after_score_lead if mover == "b"
             else after_score_lead - before_score_lead)
    return max(delta, 0.0)
```

`backend/app/sessions/service.py`:

```python
"""連続攻防セッションの進行管理。"""
import json
import sqlite3

from app import db
from app.katago.protocol import Analysis
from app.problems.extractor import stones_at
from app.sessions.judge import point_loss, verdict_for_loss
from app.sgf.board import moves_from_sgf, rc_from_gtp

MAX_PLIES = 16
SETTLED_THRESHOLD = 0.1


def _other(color: str) -> str:
    return "w" if color == "b" else "b"


def _region_cells(region_coords: str) -> list[int]:
    c0, r0, c1, r1 = (int(x) for x in region_coords.split(","))
    return [row * 19 + col for row in range(r0, r1 + 1)
            for col in range(c0, c1 + 1)]


def _ownership_settled(prev: tuple | None, cur: tuple | None,
                       region_coords: str) -> bool:
    if prev is None or cur is None:
        return False
    cells = _region_cells(region_coords)
    diff = sum(abs(cur[i] - prev[i]) for i in cells) / len(cells)
    return diff < SETTLED_THRESHOLD


def _snapshot(analysis: Analysis) -> str:
    return json.dumps({
        "score_lead": analysis.score_lead,
        "winrate": analysis.winrate,
        "candidates": [
            {"move": c.move, "score_lead": c.score_lead, "winrate": c.winrate,
             "visits": c.visits, "pv": list(c.pv)}
            for c in analysis.candidates[:5]
        ],
        "ownership": list(analysis.ownership) if analysis.ownership else None,
    })


class PracticeService:
    def __init__(self, conn: sqlite3.Connection, engine, *,
                 visits: int = 50) -> None:
        self._conn = conn
        self._engine = engine
        self._visits = visits

    def start(self, problem_id: int) -> dict:
        problem = db.get_problem(self._conn, problem_id)
        if problem is None:
            raise KeyError(f"problem {problem_id} not found")
        session_id = db.insert_session(self._conn, problem_id)
        keys = ("id", "sgf", "to_play", "region", "region_coords", "theme",
                "difficulty")
        return {"session_id": session_id,
                "problem": {k: problem[k] for k in keys}}

    def _load_state(self, session_id: int) -> tuple[dict, dict, list[dict]]:
        session = db.get_session(self._conn, session_id)
        if session is None:
            raise KeyError(f"session {session_id} not found")
        problem = db.get_problem(self._conn, session["problem_id"])
        session_moves = db.list_session_moves(self._conn, session_id)
        return session, problem, session_moves

    def _current_moves(self, problem: dict,
                       session_moves: list[dict]) -> list[tuple[str, str]]:
        moves = moves_from_sgf(problem["sgf"])
        color = problem["to_play"]
        for row in session_moves:
            moves.append((color, row["move"]))
            color = _other(color)
        return moves

    def _validate_vertex(self, moves: list[tuple[str, str]],
                         vertex: str) -> None:
        row_col = rc_from_gtp(vertex)  # 形式不正はここで ValueError
        if row_col in stones_at(moves):
            raise ValueError(f"vertex {vertex} is occupied")

    def _prev_snapshot(self, problem: dict,
                       session_moves: list[dict]) -> dict:
        if session_moves:
            return json.loads(session_moves[-1]["analysis_json"])
        return json.loads(problem["analysis_json"])

    def play_move(self, session_id: int, vertex: str) -> dict:
        session, problem, session_moves = self._load_state(session_id)
        if session["finished_at"] is not None:
            raise ValueError("session already finished")
        moves = self._current_moves(problem, session_moves)
        self._validate_vertex(moves, vertex)
        user_color = (problem["to_play"] if len(session_moves) % 2 == 0
                      else _other(problem["to_play"]))
        prev = self._prev_snapshot(problem, session_moves)

        moves_after_user = moves + [(user_color, vertex)]
        after_user = self._engine.analyze(moves_after_user,
                                          max_visits=self._visits,
                                          include_ownership=True)
        user_loss = point_loss(prev["score_lead"], after_user.score_lead,
                               user_color)
        move_number = len(session_moves) + 1
        db.insert_move(self._conn, session_id, move_number=move_number,
                       move=vertex, player="user", point_loss=user_loss,
                       analysis_json=_snapshot(after_user))

        engine_move, after_engine = self._engine_reply(
            session_id, moves_after_user, after_user, move_number)

        finished, result = self._maybe_finish(
            session_id, prev, after_engine or after_user,
            problem["region_coords"], move_number + (1 if engine_move else 0))
        return {
            "user_move": {"move": vertex, "point_loss": user_loss,
                          "verdict": verdict_for_loss(user_loss)},
            "engine_move": engine_move,
            "score_lead": (after_engine or after_user).score_lead,
            "finished": finished,
            "result": result,
        }

    def _engine_reply(self, session_id: int, moves: list, after_user: Analysis,
                      move_number: int):
        if not after_user.candidates:
            return None, None
        engine_vertex = after_user.candidates[0].move
        engine_color = _other(moves[-1][0])
        after_engine = self._engine.analyze(
            moves + [(engine_color, engine_vertex)],
            max_visits=self._visits, include_ownership=True)
        engine_loss = point_loss(after_user.score_lead,
                                 after_engine.score_lead, engine_color)
        db.insert_move(self._conn, session_id, move_number=move_number + 1,
                       move=engine_vertex, player="engine",
                       point_loss=engine_loss,
                       analysis_json=_snapshot(after_engine))
        return engine_vertex, after_engine

    def _maybe_finish(self, session_id: int, prev: dict, last: Analysis,
                      region_coords: str, total_plies: int):
        prev_own = tuple(prev["ownership"]) if prev.get("ownership") else None
        settled = _ownership_settled(prev_own, last.ownership, region_coords)
        if total_plies < MAX_PLIES and not settled:
            return False, None
        moves = db.list_session_moves(self._conn, session_id)
        total_loss = sum(m["point_loss"] for m in moves
                         if m["player"] == "user")
        verdict = verdict_for_loss(total_loss)
        db.finish_session(self._conn, session_id, total_loss=total_loss,
                          verdict=verdict)
        return True, {"total_loss": total_loss, "verdict": verdict}
```

- [ ] **Step 5: テストが通ることを確認**

Run: `cd backend && python -m pytest tests/test_judge.py tests/test_session_service.py -v`
Expected: 8 passed

- [ ] **Step 6: Commit**

```bash
git add backend/app/sessions/ backend/tests/test_judge.py backend/tests/test_session_service.py
git commit -m "feat: 目数損判定と攻防セッションサービスを追加"
```

---

### Task 10: REST API(problems / sessions / stats / 生成ジョブ)

**Files:**
- Create: `backend/app/api/__init__.py`, `backend/app/api/problems.py`, `backend/app/api/sessions.py`, `backend/app/api/stats.py`
- Modify: `backend/app/main.py`(ルータ登録 + lifespan で conn/engine 構築)
- Test: `backend/tests/test_api.py`

**Interfaces:**
- Consumes: Task 1–9 の全公開関数
- Produces(HTTP、すべてエンベロープ形式):
  - `GET /api/problems?theme=&region=` → `data: [problem…]`(analysis_json/source_meta はパース済み `analysis`/`source` として返す)
  - `GET /api/problems/{id}` → 404 時 `{"success": false, ..., "error": "problem not found"}`
  - `POST /api/problems/generate` body `{"fetch_limit": int = 20, "max_problems": int = 10}` → バックグラウンドスレッドで fetch+generate 実行、`data: {"status": "started"}`。既に実行中なら 409
  - `GET /api/problems/generate/status` → `data: {"running": bool, "stored": int | null, "error": str | null}`
  - `POST /api/sessions` body `{"problem_id": int}` → PracticeService.start の戻り値
  - `POST /api/sessions/{id}/moves` body `{"move": "Q16"}` → play_move の戻り値。不正着手は 400
  - `GET /api/sessions/{id}/review` → `data: {"session", "problem", "moves": [{…, "analysis": parsed}]}`
  - `GET /api/stats` → `db.stats_by_theme` の結果
- `main.py` は環境変数 `DB_PATH`(default `./data/gogo.db`)、`KATAGO_CMD`(default `katago analysis -config /app/katago/analysis.cfg -model /app/katago/model.bin.gz`)、`KATAGO_VISITS`(default `50`)を読む。`app.state.conn` / `app.state.engine` / `app.state.service` / `app.state.generation` に保持。テストは lifespan を使わず `app.state` を直接差し替える

- [ ] **Step 1: 失敗するテストを書く**

`backend/tests/test_api.py`:

```python
import json

from fastapi.testclient import TestClient

from app import db
from app.katago.protocol import Analysis, MoveCandidate
from app.main import app
from app.sessions.service import PracticeService
from app.sgf.board import sgf_from_moves

FLAT_OWNERSHIP = tuple([0.0] * 361)


class LoopEngine:
    """常に同じ解析を返す(API テスト用)。"""

    def analyze(self, moves, *, max_visits, include_ownership=False):
        return Analysis(
            score_lead=1.0, winrate=0.55,
            candidates=(MoveCandidate("D5", 1.0, 0.55, 30, ("D5",)),),
            ownership=FLAT_OWNERSHIP if include_ownership else None,
        )


def setup_app() -> TestClient:
    conn = db.get_conn(":memory:")
    engine = LoopEngine()
    app.state.conn = conn
    app.state.engine = engine
    app.state.service = PracticeService(conn, engine)
    app.state.generation = {"running": False, "stored": None, "error": None}
    return TestClient(app)


def seed_problem(client: TestClient) -> int:
    return db.insert_problem(
        app.state.conn, sgf=sgf_from_moves([("b", "Q16"), ("w", "D4")]),
        region="corner", region_coords="0,0,8,8", to_play="b",
        theme="attack", difficulty=2.0,
        analysis_json=json.dumps({"score_lead": 2.0, "winrate": 0.6,
                                  "candidates": []}),
        source_meta=json.dumps({"source": "ogs"}))


def test_list_and_get_problems():
    client = setup_app()
    pid = seed_problem(client)
    listed = client.get("/api/problems").json()
    assert listed["success"] is True
    assert listed["data"][0]["id"] == pid
    assert listed["data"][0]["analysis"]["score_lead"] == 2.0
    missing = client.get("/api/problems/999")
    assert missing.status_code == 404
    assert missing.json()["success"] is False


def test_session_flow_start_move_review():
    client = setup_app()
    pid = seed_problem(client)
    started = client.post("/api/sessions", json={"problem_id": pid}).json()
    sid = started["data"]["session_id"]
    moved = client.post(f"/api/sessions/{sid}/moves",
                        json={"move": "C3"}).json()
    assert moved["success"] is True
    assert moved["data"]["engine_move"] == "D5"
    review = client.get(f"/api/sessions/{sid}/review").json()
    assert review["data"]["problem"]["id"] == pid
    assert len(review["data"]["moves"]) == 2


def test_invalid_move_returns_400():
    client = setup_app()
    pid = seed_problem(client)
    sid = client.post("/api/sessions",
                      json={"problem_id": pid}).json()["data"]["session_id"]
    res = client.post(f"/api/sessions/{sid}/moves", json={"move": "Q16"})
    assert res.status_code == 400
    assert res.json()["success"] is False


def test_stats_endpoint_returns_envelope():
    client = setup_app()
    res = client.get("/api/stats").json()
    assert res["success"] is True
    assert res["data"] == []


def test_generate_status_reports_idle():
    client = setup_app()
    res = client.get("/api/problems/generate/status").json()
    assert res["data"] == {"running": False, "stored": None, "error": None}
```

- [ ] **Step 2: 失敗を確認**

Run: `cd backend && python -m pytest tests/test_api.py -v`
Expected: FAIL(ルータ未定義)

- [ ] **Step 3: 実装**

`backend/app/api/__init__.py`: 空ファイル。

`backend/app/api/problems.py`:

```python
"""問題 API。"""
import json
import threading

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import db
from app.envelope import err, ok
from app.problems.generator import generate_problems
from app.sgf.fetcher import fetch_and_store

router = APIRouter()

OGS_BASE_URL = "https://online-go.com"


def _public_problem(row: dict) -> dict:
    slim = {k: v for k, v in row.items()
            if k not in ("analysis_json", "source_meta")}
    slim["analysis"] = json.loads(row["analysis_json"])
    slim["source"] = json.loads(row["source_meta"])
    return slim


@router.get("/api/problems")
def list_problems(request: Request, theme: str | None = None,
                  region: str | None = None) -> dict:
    rows = db.list_problems(request.app.state.conn, theme=theme,
                            region=region)
    return ok([_public_problem(r) for r in rows])


@router.get("/api/problems/generate/status")
def generate_status(request: Request) -> dict:
    return ok(dict(request.app.state.generation))


@router.get("/api/problems/{problem_id}")
def get_problem(request: Request, problem_id: int):
    row = db.get_problem(request.app.state.conn, problem_id)
    if row is None:
        return JSONResponse(err("problem not found"), status_code=404)
    return ok(_public_problem(row))


class GenerateRequest(BaseModel):
    fetch_limit: int = Field(default=20, ge=1, le=200)
    max_problems: int = Field(default=10, ge=1, le=100)


def _run_generation(state, req: GenerateRequest) -> None:
    try:
        with httpx.Client(base_url=OGS_BASE_URL, timeout=30.0) as client:
            fetch_and_store(state.conn, client, limit=req.fetch_limit)
        stored = generate_problems(state.conn, state.engine,
                                   max_problems=req.max_problems)
        state.generation.update(running=False, stored=stored, error=None)
    except Exception as exc:  # バッチはどんな失敗でも状態に記録して終了
        state.generation.update(running=False, stored=None, error=str(exc))


@router.post("/api/problems/generate")
def trigger_generate(request: Request, body: GenerateRequest):
    state = request.app.state
    if state.generation["running"]:
        return JSONResponse(err("generation already running"),
                            status_code=409)
    state.generation.update(running=True, stored=None, error=None)
    thread = threading.Thread(target=_run_generation, args=(state, body),
                              daemon=True)
    thread.start()
    return ok({"status": "started"})
```

`backend/app/api/sessions.py`:

```python
"""セッション API。"""
import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import db
from app.envelope import err, ok

router = APIRouter()


class StartRequest(BaseModel):
    problem_id: int


class MoveRequest(BaseModel):
    move: str


@router.post("/api/sessions")
def start_session(request: Request, body: StartRequest):
    try:
        return ok(request.app.state.service.start(body.problem_id))
    except KeyError:
        return JSONResponse(err("problem not found"), status_code=404)


@router.post("/api/sessions/{session_id}/moves")
def play_move(request: Request, session_id: int, body: MoveRequest):
    try:
        return ok(request.app.state.service.play_move(session_id, body.move))
    except KeyError:
        return JSONResponse(err("session not found"), status_code=404)
    except ValueError as exc:
        return JSONResponse(err(str(exc)), status_code=400)


@router.get("/api/sessions/{session_id}/review")
def review(request: Request, session_id: int):
    conn = request.app.state.conn
    session = db.get_session(conn, session_id)
    if session is None:
        return JSONResponse(err("session not found"), status_code=404)
    problem = db.get_problem(conn, session["problem_id"])
    moves = []
    for row in db.list_session_moves(conn, session_id):
        move = {k: v for k, v in row.items() if k != "analysis_json"}
        move["analysis"] = json.loads(row["analysis_json"])
        moves.append(move)
    problem_public = {k: v for k, v in problem.items()
                      if k not in ("analysis_json", "source_meta")}
    problem_public["analysis"] = json.loads(problem["analysis_json"])
    return ok({"session": session, "problem": problem_public, "moves": moves})
```

`backend/app/api/stats.py`:

```python
"""統計 API。"""
from fastapi import APIRouter, Request

from app import db
from app.envelope import ok

router = APIRouter()


@router.get("/api/stats")
def stats(request: Request) -> dict:
    return ok(db.stats_by_theme(request.app.state.conn))
```

`backend/app/main.py` を全面置換:

```python
import os
import shlex
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import db
from app.api import problems, sessions, stats
from app.envelope import ok
from app.katago.engine import KatagoEngine
from app.sessions.service import PracticeService

DEFAULT_KATAGO_CMD = ("katago analysis -config /app/katago/analysis.cfg"
                      " -model /app/katago/model.bin.gz")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db_path = os.environ.get("DB_PATH", "./data/gogo.db")
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    conn = db.get_conn(db_path)
    engine = KatagoEngine.from_command(
        shlex.split(os.environ.get("KATAGO_CMD", DEFAULT_KATAGO_CMD)))
    visits = int(os.environ.get("KATAGO_VISITS", "50"))
    app.state.conn = conn
    app.state.engine = engine
    app.state.service = PracticeService(conn, engine, visits=visits)
    app.state.generation = {"running": False, "stored": None, "error": None}
    yield
    engine.close()
    conn.close()


app = FastAPI(title="go-go", lifespan=lifespan)
app.include_router(problems.router)
app.include_router(sessions.router)
app.include_router(stats.router)


@app.get("/api/health")
def health() -> dict:
    return ok({"status": "ok"})
```

- [ ] **Step 4: 全テストが通ることを確認**

Run: `cd backend && python -m pytest tests/ -v --cov=app --cov-report=term-missing`
Expected: 全 passed、カバレッジ 80% 以上(不足していればカバレッジ表を見て未到達分岐のテストを追加)

- [ ] **Step 5: Commit**

```bash
git add backend/app/ backend/tests/test_api.py
git commit -m "feat: problems/sessions/stats REST APIを追加"
```

---

### Task 11: backend Docker 化(KataGo Eigen + モデル同梱)

**Files:**
- Create: `backend/Dockerfile`, `backend/katago/analysis.cfg`, `docker-compose.yml`(backend のみ。frontend は Task 14 で追記)

**Interfaces:**
- Consumes: Task 10 の `main.py`(環境変数 `DB_PATH` / `KATAGO_CMD` / `KATAGO_VISITS`)
- Produces: `docker compose up backend` で `http://localhost:8000/api/health` が 200 を返す環境

このタスクはユニットテストではなく実挙動で検証する(Docker ビルド検証タスク)。

- [ ] **Step 1: analysis.cfg を書く**

`backend/katago/analysis.cfg`:

```
logDir = /data/katago_logs
maxVisits = 100
numAnalysisThreads = 1
numSearchThreads = 4
nnMaxBatchSize = 8
reportAnalysisWinratesAs = BLACK
```

注: `reportAnalysisWinratesAs = BLACK` は必須。protocol.py は scoreLead/winrate を常に黒視点として扱う前提。

- [ ] **Step 2: Dockerfile を書く**

`backend/Dockerfile`:

```dockerfile
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl unzip libzip4 && rm -rf /var/lib/apt/lists/*

# KataGo Eigen (CPU) バイナリ。URL が 404 の場合は
# https://github.com/lightvector/KataGo/releases で最新の eigen-linux-x64 を確認して差し替える
ARG KATAGO_URL=https://github.com/lightvector/KataGo/releases/download/v1.15.3/katago-v1.15.3-eigen-linux-x64.zip
RUN curl -fsSL "$KATAGO_URL" -o /tmp/katago.zip \
    && unzip /tmp/katago.zip -d /tmp/katago-dist \
    && install -m 755 /tmp/katago-dist/katago /usr/local/bin/katago \
    && rm -rf /tmp/katago.zip /tmp/katago-dist

# CPU で実用速度が出る小型ネット(b10c128)。より強くしたい場合は
# https://katagotraining.org/networks/ の b18c384nbt に差し替え可
ARG MODEL_URL=https://github.com/lightvector/KataGo/releases/download/v1.4.5/g170e-b10c128-s1141046784-d204142634.bin.gz
RUN mkdir -p /app/katago && curl -fsSL "$MODEL_URL" -o /app/katago/model.bin.gz

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY katago/analysis.cfg ./katago/analysis.cfg

ENV DB_PATH=/data/gogo.db
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 3: docker-compose.yml(backend のみ)を書く**

`docker-compose.yml`(リポジトリ直下):

```yaml
services:
  backend:
    build: ./backend
    ports:
      - "8000:8000"
    volumes:
      - gogo-data:/data
    environment:
      DB_PATH: /data/gogo.db
      KATAGO_VISITS: "50"

volumes:
  gogo-data:
```

- [ ] **Step 4: ビルドして検証**

Run:

```bash
docker compose build backend
docker compose run --rm backend katago version
docker compose up -d backend
sleep 5 && curl -s http://localhost:8000/api/health
```

Expected: `katago version` が `KataGo v1.15.3` 等を表示し、health が `{"success":true,...}` を返す。KATAGO_URL/MODEL_URL が 404 だったら GitHub releases で現行 URL を確認して ARG を修正する。

さらに実エンジン疎通(1 回だけ実解析):

```bash
docker compose exec backend python -c "
from app.katago.engine import KatagoEngine
import shlex, os
engine = KatagoEngine.from_command(shlex.split(os.environ.get('KATAGO_CMD', 'katago analysis -config /app/katago/analysis.cfg -model /app/katago/model.bin.gz')))
print(engine.analyze([('b', 'Q16')], max_visits=10).candidates[0].move)
engine.close()
"
docker compose down
```

Expected: 妥当な着手(例 `D4` など)が表示される。

- [ ] **Step 5: Commit**

```bash
git add backend/Dockerfile backend/katago/analysis.cfg docker-compose.yml
git commit -m "chore: KataGo同梱のbackend Dockerイメージとcomposeを追加"
```

---

### Task 12: frontend 基盤(Vite + API クライアント + SVG 盤面コンポーネント)

**Files:**
- Create: `frontend/`(Vite scaffold)、`frontend/src/types.ts`, `frontend/src/api/client.ts`, `frontend/src/components/Board.tsx`
- Test: `frontend/tests/Board.test.tsx`, `frontend/tests/client.test.ts`

**Interfaces:**
- Consumes: Task 10 の REST API(エンベロープ形式)
- Produces:
  - `types.ts`: `Envelope<T> = {success: boolean; data: T | null; error: string | null}`、`Problem`, `SessionStart`, `MoveResult`, `ReviewData`, `StatRow`(API の JSON 形状と一致させる)
  - `client.ts`: `apiGet<T>(path: string): Promise<T>` / `apiPost<T>(path: string, body: unknown): Promise<T>`(エンベロープを剥がし、`success: false` は `Error(error)` を throw)
  - `Board.tsx`: `<Board stones lastMove highlightRect pv ownership onPlay />`
    - `stones: {vertex: string; color: "b" | "w"}[]`
    - `lastMove?: string`(最終手マーク)
    - `highlightRect?: [number, number, number, number]`(c0,r0,c1,r1 の出題領域枠)
    - `pv?: string[]`(読み筋を 1,2,3… の番号付き半透明石で表示)
    - `ownership?: number[]`(361 要素、黒 +1〜白 -1 をセル背景色で表示)
    - `onPlay?: (vertex: string) => void`(交点クリック)
    - GTP 座標変換は `gtpToXy(vertex): {x, y}` / `xyToGtp(x, y): string` を Board.tsx 内で export(列は I 抜き 19 文字 `ABCDEFGHJKLMNOPQRST`)

- [ ] **Step 1: scaffold**

```bash
npm create vite@latest frontend -- --template react-ts
cd frontend
npm install
npm install react-router-dom
npm install -D vitest @testing-library/react @testing-library/jest-dom jsdom @vitejs/plugin-react
```

`frontend/vite.config.ts` を置換:

```typescript
/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": "http://localhost:8000" },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./tests/setup.ts"],
  },
});
```

`frontend/tests/setup.ts`:

```typescript
import "@testing-library/jest-dom/vitest";
```

`frontend/package.json` の scripts に追加: `"test": "vitest run"`。

- [ ] **Step 2: 失敗するテストを書く**

`frontend/tests/client.test.ts`:

```typescript
import { afterEach, describe, expect, it, vi } from "vitest";
import { apiGet } from "../src/api/client";

describe("apiGet", () => {
  afterEach(() => vi.restoreAllMocks());

  it("unwraps a success envelope", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ success: true, data: [1, 2], error: null }),
    }));
    await expect(apiGet<number[]>("/api/problems")).resolves.toEqual([1, 2]);
  });

  it("throws the envelope error message on failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false,
      json: async () => ({ success: false, data: null, error: "problem not found" }),
    }));
    await expect(apiGet("/api/problems/9")).rejects.toThrow("problem not found");
  });
});
```

`frontend/tests/Board.test.tsx`:

```typescript
import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Board, { gtpToXy, xyToGtp } from "../src/components/Board";

describe("coordinate helpers", () => {
  it("converts GTP to x/y and back, skipping I", () => {
    expect(gtpToXy("A1")).toEqual({ x: 0, y: 18 }); // y は SVG 上から
    expect(gtpToXy("Q16")).toEqual({ x: 15, y: 3 });
    expect(xyToGtp(8, 18)).toBe("J1");
  });
});

describe("Board", () => {
  it("renders stones and fires onPlay for empty intersections", () => {
    const onPlay = vi.fn();
    const { container } = render(
      <Board stones={[{ vertex: "Q16", color: "b" }]} onPlay={onPlay} />,
    );
    expect(container.querySelectorAll("circle.stone")).toHaveLength(1);
    const overlay = container.querySelector('[data-vertex="D4"]')!;
    fireEvent.click(overlay);
    expect(onPlay).toHaveBeenCalledWith("D4");
  });

  it("does not fire onPlay on occupied intersections", () => {
    const onPlay = vi.fn();
    const { container } = render(
      <Board stones={[{ vertex: "Q16", color: "b" }]} onPlay={onPlay} />,
    );
    fireEvent.click(container.querySelector('[data-vertex="Q16"]')!);
    expect(onPlay).not.toHaveBeenCalled();
  });

  it("renders highlight rect and pv numbers", () => {
    const { container, getByText } = render(
      <Board stones={[]} highlightRect={[0, 0, 8, 8]} pv={["C3", "D3"]} />,
    );
    expect(container.querySelector("rect.highlight")).toBeInTheDocument();
    expect(getByText("1")).toBeInTheDocument();
    expect(getByText("2")).toBeInTheDocument();
  });
});
```

- [ ] **Step 3: 失敗を確認**

Run: `cd frontend && npm test`
Expected: FAIL(モジュール未定義)

- [ ] **Step 4: 実装**

`frontend/src/types.ts`:

```typescript
export interface Envelope<T> {
  success: boolean;
  data: T | null;
  error: string | null;
}

export interface MoveCandidate {
  move: string;
  score_lead: number;
  winrate: number;
  visits: number;
  pv: string[];
}

export interface ProblemAnalysis {
  score_lead: number;
  winrate: number;
  candidates: MoveCandidate[];
}

export interface Problem {
  id: number;
  sgf: string;
  region: "corner" | "side";
  region_coords: string;
  to_play: "b" | "w";
  theme: "attack" | "defense";
  difficulty: number;
  analysis: ProblemAnalysis;
  created_at: string;
}

export interface SessionStart {
  session_id: number;
  problem: Pick<Problem,
    "id" | "sgf" | "to_play" | "region" | "region_coords" | "theme" | "difficulty">;
}

export interface MoveResult {
  user_move: { move: string; point_loss: number; verdict: string };
  engine_move: string | null;
  score_lead: number;
  finished: boolean;
  result: { total_loss: number; verdict: string } | null;
}

export interface ReviewMove {
  move_number: number;
  move: string;
  player: "user" | "engine";
  point_loss: number;
  analysis: ProblemAnalysis & { ownership: number[] | null };
}

export interface ReviewData {
  session: { id: number; total_loss: number | null; verdict: string | null };
  problem: Problem;
  moves: ReviewMove[];
}

export interface StatRow {
  theme: string;
  region: string;
  attempts: number;
  avg_loss: number;
  best_rate: number;
}

export interface GenerationStatus {
  running: boolean;
  stored: number | null;
  error: string | null;
}
```

`frontend/src/api/client.ts`:

```typescript
import type { Envelope } from "../types";

async function unwrap<T>(res: Response): Promise<T> {
  const envelope = (await res.json()) as Envelope<T>;
  if (!envelope.success || envelope.data === null) {
    throw new Error(envelope.error ?? `request failed (${res.status})`);
  }
  return envelope.data;
}

export async function apiGet<T>(path: string): Promise<T> {
  return unwrap<T>(await fetch(path));
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return unwrap<T>(res);
}
```

`frontend/src/components/Board.tsx`:

```tsx
const SIZE = 19;
const CELL = 30;
const MARGIN = 40;
const BOARD_PX = MARGIN * 2 + CELL * (SIZE - 1);
const GTP_COLS = "ABCDEFGHJKLMNOPQRST";
const STAR_POINTS = [3, 9, 15];

export function gtpToXy(vertex: string): { x: number; y: number } {
  const x = GTP_COLS.indexOf(vertex[0].toUpperCase());
  const row = parseInt(vertex.slice(1), 10) - 1;
  return { x, y: SIZE - 1 - row };
}

export function xyToGtp(x: number, y: number): string {
  return `${GTP_COLS[x]}${SIZE - y}`;
}

const px = (n: number) => MARGIN + n * CELL;

export interface BoardProps {
  stones: { vertex: string; color: "b" | "w" }[];
  lastMove?: string;
  highlightRect?: [number, number, number, number];
  pv?: string[];
  ownership?: number[];
  onPlay?: (vertex: string) => void;
}

export default function Board({ stones, lastMove, highlightRect, pv,
                                ownership, onPlay }: BoardProps) {
  const occupied = new Set(stones.map((s) => s.vertex));

  const lines = Array.from({ length: SIZE }, (_, i) => i);
  return (
    <svg viewBox={`0 0 ${BOARD_PX} ${BOARD_PX}`} className="board"
         style={{ maxWidth: 640, width: "100%", background: "#e3b96f" }}>
      {ownership && lines.map((y) => lines.map((x) => {
        const value = ownership[(SIZE - 1 - y) * SIZE + x];
        if (Math.abs(value) < 0.2) return null;
        const fill = value > 0 ? "#000" : "#fff";
        return <rect key={`o${x}-${y}`} x={px(x) - CELL / 2} y={px(y) - CELL / 2}
                     width={CELL} height={CELL} fill={fill}
                     opacity={Math.abs(value) * 0.35} />;
      }))}
      {lines.map((i) => (
        <g key={i} stroke="#5a4318" strokeWidth={1}>
          <line x1={px(0)} y1={px(i)} x2={px(SIZE - 1)} y2={px(i)} />
          <line x1={px(i)} y1={px(0)} x2={px(i)} y2={px(SIZE - 1)} />
        </g>
      ))}
      {STAR_POINTS.map((sx) => STAR_POINTS.map((sy) => (
        <circle key={`s${sx}-${sy}`} cx={px(sx)} cy={px(sy)} r={3}
                fill="#5a4318" />
      )))}
      {highlightRect && (() => {
        const [c0, r0, c1, r1] = highlightRect;
        const yTop = SIZE - 1 - r1;
        return <rect className="highlight" x={px(c0) - CELL / 2}
                     y={px(yTop) - CELL / 2}
                     width={(c1 - c0 + 1) * CELL} height={(r1 - r0 + 1) * CELL}
                     fill="none" stroke="#d22" strokeWidth={3}
                     strokeDasharray="8 4" />;
      })()}
      {stones.map(({ vertex, color }) => {
        const { x, y } = gtpToXy(vertex);
        return (
          <g key={vertex}>
            <circle className="stone" cx={px(x)} cy={px(y)} r={CELL * 0.47}
                    fill={color === "b" ? "#111" : "#fafafa"}
                    stroke="#333" strokeWidth={1} />
            {vertex === lastMove && (
              <circle cx={px(x)} cy={px(y)} r={CELL * 0.2} fill="none"
                      stroke={color === "b" ? "#fff" : "#111"} strokeWidth={2} />
            )}
          </g>
        );
      })}
      {pv?.map((vertex, i) => {
        const { x, y } = gtpToXy(vertex);
        const color = i % 2 === 0 ? "#111" : "#fafafa";
        return (
          <g key={`pv${i}`} opacity={0.75}>
            <circle cx={px(x)} cy={px(y)} r={CELL * 0.45} fill={color}
                    stroke="#2b7" strokeWidth={2} />
            <text x={px(x)} y={px(y) + 5} textAnchor="middle" fontSize={14}
                  fill={i % 2 === 0 ? "#fff" : "#111"}>{i + 1}</text>
          </g>
        );
      })}
      {onPlay && lines.map((y) => lines.map((x) => {
        const vertex = xyToGtp(x, y);
        if (occupied.has(vertex)) {
          return <rect key={vertex} data-vertex={vertex}
                       x={px(x) - CELL / 2} y={px(y) - CELL / 2}
                       width={CELL} height={CELL} fill="transparent" />;
        }
        return <rect key={vertex} data-vertex={vertex}
                     x={px(x) - CELL / 2} y={px(y) - CELL / 2}
                     width={CELL} height={CELL} fill="transparent"
                     style={{ cursor: "pointer" }}
                     onClick={() => onPlay(vertex)} />;
      }))}
    </svg>
  );
}
```

- [ ] **Step 5: テストが通ることを確認**

Run: `cd frontend && npm test`
Expected: 全 passed

- [ ] **Step 6: Commit**

```bash
git add frontend/
git commit -m "feat: frontend基盤とSVG盤面コンポーネントを追加"
```

---

### Task 13: frontend ページ(一覧・練習・振り返り・統計)

**Files:**
- Create: `frontend/src/sgf.ts`, `frontend/src/components/ScoreGraph.tsx`, `frontend/src/pages/ProblemList.tsx`, `frontend/src/pages/Practice.tsx`, `frontend/src/pages/Review.tsx`, `frontend/src/pages/Stats.tsx`
- Modify: `frontend/src/App.tsx`, `frontend/src/main.tsx`, `frontend/src/index.css`
- Test: `frontend/tests/sgf.test.ts`, `frontend/tests/ScoreGraph.test.tsx`, `frontend/tests/ProblemList.test.tsx`

**Interfaces:**
- Consumes: `apiGet`/`apiPost`(Task 12)、`Board`(Task 12)、Task 10 の API
- Produces:
  - `sgf.ts`: `movesFromSgf(sgf: string): { color: "b" | "w"; vertex: string }[]`(自アプリ生成 SGF 専用の軽量パーサ。`;B[pd]` 形式のみ対応、`[]`/`[tt]` は `"pass"`)
  - `ScoreGraph.tsx`: `<ScoreGraph points={{label, scoreLead, winrate}[]} selected onSelect />`(SVG 折れ線。クリックで onSelect(index))
  - 各ページ(routes: `/` 一覧, `/practice/:sessionId` 練習, `/review/:sessionId` 振り返り, `/stats` 統計)

- [ ] **Step 1: 失敗するテストを書く**

`frontend/tests/sgf.test.ts`:

```typescript
import { describe, expect, it } from "vitest";
import { movesFromSgf } from "../src/sgf";

describe("movesFromSgf", () => {
  it("parses B/W nodes into GTP vertices", () => {
    // SGF は列 a-s(左→右)・行 a-s(上→下)。pd = 16列目・上から4行目 = Q16
    const moves = movesFromSgf("(;GM[1]FF[4]SZ[19];B[pd];W[dp];B[tt])");
    expect(moves).toEqual([
      { color: "b", vertex: "Q16" },
      { color: "w", vertex: "D4" },
      { color: "b", vertex: "pass" },
    ]);
  });

  it("returns empty array for sgf without moves", () => {
    expect(movesFromSgf("(;GM[1]SZ[19])")).toEqual([]);
  });
});
```

`frontend/tests/ScoreGraph.test.tsx`:

```typescript
import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import ScoreGraph from "../src/components/ScoreGraph";

const POINTS = [
  { label: "開始", scoreLead: 2.0, winrate: 0.6 },
  { label: "1. C3", scoreLead: 1.2, winrate: 0.55 },
  { label: "2. D5", scoreLead: 1.1, winrate: 0.54 },
];

describe("ScoreGraph", () => {
  it("renders one marker per point and fires onSelect", () => {
    const onSelect = vi.fn();
    const { container } = render(
      <ScoreGraph points={POINTS} selected={0} onSelect={onSelect} />,
    );
    const markers = container.querySelectorAll("circle.marker");
    expect(markers).toHaveLength(3);
    fireEvent.click(markers[2]);
    expect(onSelect).toHaveBeenCalledWith(2);
  });
});
```

`frontend/tests/ProblemList.test.tsx`:

```typescript
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import ProblemList from "../src/pages/ProblemList";

const PROBLEM = {
  id: 1, sgf: "(;GM[1]SZ[19])", region: "corner", region_coords: "0,0,8,8",
  to_play: "b", theme: "attack", difficulty: 2.5,
  analysis: { score_lead: 2, winrate: 0.6, candidates: [] },
  created_at: "2026-07-20",
};

function stubFetch(data: unknown) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
    ok: true, json: async () => ({ success: true, data, error: null }),
  }));
}

describe("ProblemList", () => {
  afterEach(() => vi.restoreAllMocks());

  it("lists fetched problems with theme labels", async () => {
    stubFetch([PROBLEM]);
    render(<MemoryRouter><ProblemList /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/攻め/)).toBeInTheDocument());
    expect(screen.getByText(/隅/)).toBeInTheDocument();
  });

  it("shows empty state when no problems exist", async () => {
    stubFetch([]);
    render(<MemoryRouter><ProblemList /></MemoryRouter>);
    await waitFor(() =>
      expect(screen.getByText(/問題がありません/)).toBeInTheDocument());
  });
});
```

- [ ] **Step 2: 失敗を確認**

Run: `cd frontend && npm test`
Expected: 新規テストが FAIL

- [ ] **Step 3: 実装**

`frontend/src/sgf.ts`:

```typescript
const GTP_COLS = "ABCDEFGHJKLMNOPQRST";
const SIZE = 19;

export function movesFromSgf(
  sgf: string,
): { color: "b" | "w"; vertex: string }[] {
  const moves: { color: "b" | "w"; vertex: string }[] = [];
  for (const match of sgf.matchAll(/;([BW])\[([a-t]{0,2})\]/g)) {
    const color = match[1] === "B" ? "b" : "w";
    const coord = match[2];
    if (coord === "" || coord === "tt") {
      moves.push({ color, vertex: "pass" });
      continue;
    }
    const col = coord.charCodeAt(0) - 97;
    const rowFromTop = coord.charCodeAt(1) - 97;
    moves.push({ color, vertex: `${GTP_COLS[col]}${SIZE - rowFromTop}` });
  }
  return moves;
}
```

`frontend/src/components/ScoreGraph.tsx`:

```tsx
export interface GraphPoint {
  label: string;
  scoreLead: number;
  winrate: number;
}

interface Props {
  points: GraphPoint[];
  selected: number;
  onSelect: (index: number) => void;
}

const W = 560;
const H = 160;
const PAD = 30;

export default function ScoreGraph({ points, selected, onSelect }: Props) {
  if (points.length === 0) return null;
  const leads = points.map((p) => p.scoreLead);
  const min = Math.min(...leads, 0) - 1;
  const max = Math.max(...leads, 0) + 1;
  const x = (i: number) =>
    PAD + (i * (W - PAD * 2)) / Math.max(points.length - 1, 1);
  const y = (v: number) => H - PAD - ((v - min) * (H - PAD * 2)) / (max - min);
  const line = points.map((p, i) => `${x(i)},${y(p.scoreLead)}`).join(" ");
  const wr = (v: number) => H - PAD - v * (H - PAD * 2);
  const wrLine = points.map((p, i) => `${x(i)},${wr(p.winrate)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W }}>
      <line x1={PAD} y1={y(0)} x2={W - PAD} y2={y(0)}
            stroke="#999" strokeDasharray="4 4" />
      <polyline points={wrLine} fill="none" stroke="#9bd" strokeWidth={1.5} />
      <polyline points={line} fill="none" stroke="#d22" strokeWidth={2} />
      {points.map((p, i) => (
        <circle key={i} className="marker" cx={x(i)} cy={y(p.scoreLead)}
                r={i === selected ? 7 : 5}
                fill={i === selected ? "#d22" : "#fff"}
                stroke="#d22" style={{ cursor: "pointer" }}
                onClick={() => onSelect(i)}>
          <title>{`${p.label}: 黒リード ${p.scoreLead.toFixed(1)}目`}</title>
        </circle>
      ))}
    </svg>
  );
}
```

`frontend/src/pages/ProblemList.tsx`:

```tsx
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiGet, apiPost } from "../api/client";
import type { GenerationStatus, Problem, SessionStart } from "../types";

const THEME_LABEL: Record<string, string> = { attack: "攻め", defense: "守り" };
const REGION_LABEL: Record<string, string> = { corner: "隅", side: "辺" };
const POLL_MS = 3000;

export default function ProblemList() {
  const [problems, setProblems] = useState<Problem[] | null>(null);
  const [theme, setTheme] = useState("");
  const [region, setRegion] = useState("");
  const [status, setStatus] = useState<GenerationStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  const load = useCallback(async () => {
    const params = new URLSearchParams();
    if (theme) params.set("theme", theme);
    if (region) params.set("region", region);
    const query = params.toString() ? `?${params}` : "";
    try {
      setProblems(await apiGet<Problem[]>(`/api/problems${query}`));
    } catch (e) {
      setError((e as Error).message);
    }
  }, [theme, region]);

  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    if (!status?.running) return;
    const timer = setInterval(async () => {
      try {
        const next = await apiGet<GenerationStatus>(
          "/api/problems/generate/status");
        setStatus(next);
        if (!next.running) void load();
      } catch (e) {
        setError((e as Error).message);
      }
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [status?.running, load]);

  const generate = async () => {
    try {
      await apiPost("/api/problems/generate", {});
      setStatus({ running: true, stored: null, error: null });
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const start = async (problemId: number) => {
    try {
      const started = await apiPost<SessionStart>("/api/sessions",
        { problem_id: problemId });
      navigate(`/practice/${started.session_id}`,
        { state: started });
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <div>
      <h1>問題一覧</h1>
      {error && <p className="error">{error}</p>}
      <div className="toolbar">
        <select value={theme} onChange={(e) => setTheme(e.target.value)}>
          <option value="">テーマ: 全て</option>
          <option value="attack">攻め</option>
          <option value="defense">守り</option>
        </select>
        <select value={region} onChange={(e) => setRegion(e.target.value)}>
          <option value="">場所: 全て</option>
          <option value="corner">隅</option>
          <option value="side">辺</option>
        </select>
        <button onClick={generate} disabled={status?.running ?? false}>
          {status?.running ? "生成中…" : "棋譜から問題を生成"}
        </button>
        {status && !status.running && status.stored !== null &&
          <span>{status.stored} 問を生成しました</span>}
        {status?.error && <span className="error">{status.error}</span>}
      </div>
      {problems && problems.length === 0 && (
        <p>問題がありません。「棋譜から問題を生成」を押してください。</p>
      )}
      <ul className="problems">
        {problems?.map((p) => (
          <li key={p.id}>
            <button onClick={() => start(p.id)}>
              #{p.id} {REGION_LABEL[p.region]}の{THEME_LABEL[p.theme]}
              (難易度 {p.difficulty.toFixed(1)} /
               {p.to_play === "b" ? " 黒番" : " 白番"})
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
```

`frontend/src/pages/Practice.tsx`:

```tsx
import { useMemo, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { apiPost } from "../api/client";
import Board from "../components/Board";
import { movesFromSgf } from "../sgf";
import type { MoveResult, SessionStart } from "../types";

const VERDICT_LABEL: Record<string, string> = {
  best: "最善", ok: "許容", bad: "失敗",
};

export default function Practice() {
  const { sessionId } = useParams();
  const started = useLocation().state as SessionStart | null;
  const [plies, setPlies] = useState<{ color: "b" | "w"; vertex: string }[]>([]);
  const [feedback, setFeedback] = useState<MoveResult[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const problem = started?.problem;
  const baseMoves = useMemo(
    () => (problem ? movesFromSgf(problem.sgf) : []), [problem]);
  if (!problem) {
    return <p>セッション情報がありません。<Link to="/">一覧へ戻る</Link></p>;
  }

  const allMoves = [...baseMoves, ...plies];
  const stones = allMoves.filter((m) => m.vertex !== "pass")
    .map((m) => ({ vertex: m.vertex, color: m.color }));
  const lastResult = feedback[feedback.length - 1];
  const finished = lastResult?.finished ?? false;
  const userColor = (n: number): "b" | "w" =>
    n % 2 === 0 ? problem.to_play : (problem.to_play === "b" ? "w" : "b");

  const play = async (vertex: string) => {
    if (busy || finished) return;
    setBusy(true);
    setError(null);
    try {
      const result = await apiPost<MoveResult>(
        `/api/sessions/${sessionId}/moves`, { move: vertex });
      const added: { color: "b" | "w"; vertex: string }[] =
        [{ color: userColor(plies.length), vertex }];
      if (result.engine_move) {
        added.push({ color: userColor(plies.length + 1),
                     vertex: result.engine_move });
      }
      setPlies((prev) => [...prev, ...added]);
      setFeedback((prev) => [...prev, result]);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const rect = problem.region_coords.split(",").map(Number) as
    [number, number, number, number];
  return (
    <div>
      <h1>攻防練習 — {problem.region === "corner" ? "隅" : "辺"}の
        {problem.theme === "attack" ? "攻め" : "守り"}
        ({problem.to_play === "b" ? "黒番" : "白番"})</h1>
      {error && <p className="error">{error}</p>}
      <Board stones={stones} highlightRect={rect}
             lastMove={stones[stones.length - 1]?.vertex}
             onPlay={busy || finished ? undefined : play} />
      {busy && <p>KataGo 思考中…</p>}
      <ol>
        {feedback.map((f, i) => (
          <li key={i}>
            {f.user_move.move}: 損 {f.user_move.point_loss.toFixed(1)} 目
            ({VERDICT_LABEL[f.user_move.verdict]})
            {f.engine_move && ` → 応手 ${f.engine_move}`}
          </li>
        ))}
      </ol>
      {finished && lastResult?.result && (
        <p>
          決着: 合計損 {lastResult.result.total_loss.toFixed(1)} 目
          ({VERDICT_LABEL[lastResult.result.verdict]})
          — <Link to={`/review/${sessionId}`}>振り返りを見る</Link>
        </p>
      )}
    </div>
  );
}
```

`frontend/src/pages/Review.tsx`:

```tsx
import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { apiGet } from "../api/client";
import Board from "../components/Board";
import ScoreGraph from "../components/ScoreGraph";
import { movesFromSgf } from "../sgf";
import type { ProblemAnalysis, ReviewData } from "../types";

export default function Review() {
  const { sessionId } = useParams();
  const [data, setData] = useState<ReviewData | null>(null);
  const [index, setIndex] = useState(0);  // 0 = 出題局面
  const [showPv, setShowPv] = useState(true);
  const [showOwnership, setShowOwnership] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<ReviewData>(`/api/sessions/${sessionId}/review`)
      .then(setData)
      .catch((e) => setError((e as Error).message));
  }, [sessionId]);

  const baseMoves = useMemo(
    () => (data ? movesFromSgf(data.problem.sgf) : []), [data]);
  if (error) return <p className="error">{error}</p>;
  if (!data) return <p>読み込み中…</p>;

  const toPlay = data.problem.to_play;
  const sessionPlies = data.moves.map((m, i) => ({
    color: (i % 2 === 0 ? toPlay : toPlay === "b" ? "w" : "b") as "b" | "w",
    vertex: m.move,
  }));
  const visible = [...baseMoves, ...sessionPlies.slice(0, index)];
  const stones = visible.filter((m) => m.vertex !== "pass")
    .map((m) => ({ vertex: m.vertex, color: m.color }));

  // index 手目を打つ「前」の解析(最善手比較の根拠)
  const prevAnalysis = (i: number): ProblemAnalysis =>
    i <= 0 ? data.problem.analysis : data.moves[i - 1].analysis;
  const selectedMove = index > 0 ? data.moves[index - 1] : null;
  const bestPv = selectedMove && showPv
    ? prevAnalysis(index - 1).candidates[0]?.pv ?? []
    : [];
  const ownership = selectedMove?.analysis.ownership ?? null;

  const points = [
    { label: "開始", scoreLead: data.problem.analysis.score_lead,
      winrate: data.problem.analysis.winrate },
    ...data.moves.map((m) => ({
      label: `${m.move_number}. ${m.move}`,
      scoreLead: m.analysis.score_lead,
      winrate: m.analysis.winrate,
    })),
  ];
  const rect = data.problem.region_coords.split(",").map(Number) as
    [number, number, number, number];
  return (
    <div>
      <h1>振り返り — セッション #{data.session.id}
        {data.session.verdict && `(${data.session.verdict})`}</h1>
      <Board stones={stones} highlightRect={rect}
             lastMove={stones[stones.length - 1]?.vertex}
             pv={showPv && index > 0 ? bestPv.slice(0, 5) : undefined}
             ownership={showOwnership && ownership ? ownership : undefined} />
      <ScoreGraph points={points} selected={index} onSelect={setIndex} />
      <label>
        <input type="checkbox" checked={showPv}
               onChange={(e) => setShowPv(e.target.checked)} />
        最善手の読み筋を表示
      </label>
      <label>
        <input type="checkbox" checked={showOwnership}
               onChange={(e) => setShowOwnership(e.target.checked)} />
        地の帰属(ownership)を表示
      </label>
      <ol>
        {data.moves.map((m, i) => (
          <li key={m.move_number}
              className={index === i + 1 ? "selected" : ""}
              onClick={() => setIndex(i + 1)}
              style={{ cursor: "pointer" }}>
            {m.player === "user" ? "あなた" : "KataGo"} {m.move}
            — 損 {m.point_loss.toFixed(1)} 目
            {m.player === "user" && m.point_loss >= 1 && (
              <span>(最善は {prevAnalysis(i).candidates[0]?.move ?? "—"})</span>
            )}
          </li>
        ))}
      </ol>
      <Link to="/">一覧へ戻る</Link>
    </div>
  );
}
```

`frontend/src/pages/Stats.tsx`:

```tsx
import { useEffect, useState } from "react";
import { apiGet } from "../api/client";
import type { StatRow } from "../types";

const LABEL: Record<string, string> = {
  attack: "攻め", defense: "守り", corner: "隅", side: "辺",
};

export default function Stats() {
  const [rows, setRows] = useState<StatRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<StatRow[]>("/api/stats").then(setRows)
      .catch((e) => setError((e as Error).message));
  }, []);

  if (error) return <p className="error">{error}</p>;
  if (!rows) return <p>読み込み中…</p>;
  if (rows.length === 0) return <p>まだ記録がありません。</p>;
  return (
    <table>
      <thead>
        <tr><th>テーマ</th><th>場所</th><th>回数</th>
            <th>平均損(目)</th><th>最善率</th></tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={`${r.theme}-${r.region}`}>
            <td>{LABEL[r.theme]}</td>
            <td>{LABEL[r.region]}</td>
            <td>{r.attempts}</td>
            <td>{r.avg_loss.toFixed(1)}</td>
            <td>{(r.best_rate * 100).toFixed(0)}%</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
```

`frontend/src/App.tsx` を置換:

```tsx
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import ProblemList from "./pages/ProblemList";
import Practice from "./pages/Practice";
import Review from "./pages/Review";
import Stats from "./pages/Stats";

export default function App() {
  return (
    <BrowserRouter>
      <nav>
        <Link to="/">問題一覧</Link> | <Link to="/stats">統計</Link>
      </nav>
      <Routes>
        <Route path="/" element={<ProblemList />} />
        <Route path="/practice/:sessionId" element={<Practice />} />
        <Route path="/review/:sessionId" element={<Review />} />
        <Route path="/stats" element={<Stats />} />
      </Routes>
    </BrowserRouter>
  );
}
```

`frontend/src/main.tsx`(scaffold のままなら App import を確認するのみ)。
`frontend/src/index.css` は scaffold の内容を最小限に置換:

```css
body { font-family: system-ui, sans-serif; margin: 1rem auto; max-width: 720px; }
nav { margin-bottom: 1rem; }
.error { color: #c00; }
.toolbar { display: flex; gap: 0.5rem; align-items: center; flex-wrap: wrap; }
.problems { list-style: none; padding: 0; display: grid; gap: 0.4rem; }
li.selected { background: #ffe9c7; }
table { border-collapse: collapse; }
td, th { border: 1px solid #ccc; padding: 0.4rem 0.8rem; }
```

- [ ] **Step 4: テストが通ることを確認**

Run: `cd frontend && npm test && npx tsc --noEmit`
Expected: 全 passed、型エラーなし

- [ ] **Step 5: Commit**

```bash
git add frontend/src frontend/tests
git commit -m "feat: 問題一覧・練習・振り返り・統計ページを追加"
```

---

### Task 14: frontend Docker 化 + compose 完成 + README

**Files:**
- Create: `frontend/nginx.conf`, `frontend/Dockerfile`
- Modify: `docker-compose.yml`(frontend サービス追記)、`README.md`

**Interfaces:**
- Consumes: Task 11 の backend サービス(compose 内ホスト名 `backend`)
- Produces: `docker compose up` で `http://localhost:3000` からアプリ全体が使える状態

- [ ] **Step 1: nginx.conf を書く**

`frontend/nginx.conf`:

```nginx
server {
    listen 80;
    root /usr/share/nginx/html;
    index index.html;

    location /api/ {
        proxy_pass http://backend:8000;
        proxy_read_timeout 300s;
    }

    location / {
        try_files $uri /index.html;
    }
}
```

`proxy_read_timeout 300s` は KataGo の長考(生成バッチ)対策。

- [ ] **Step 2: Dockerfile を書く**

`frontend/Dockerfile`:

```dockerfile
FROM node:22-alpine AS build
WORKDIR /build
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /build/dist /usr/share/nginx/html
```

- [ ] **Step 3: docker-compose.yml に frontend を追記**

`docker-compose.yml` を以下に置換:

```yaml
services:
  backend:
    build: ./backend
    ports:
      - "8000:8000"
    volumes:
      - gogo-data:/data
    environment:
      DB_PATH: /data/gogo.db
      KATAGO_VISITS: "50"

  frontend:
    build: ./frontend
    ports:
      - "3000:80"
    depends_on:
      - backend

volumes:
  gogo-data:
```

- [ ] **Step 4: README.md を書く**

`README.md` を置換:

```markdown
# go-go — 囲碁 隅・辺攻防トレーナー

実戦頻出の隅・辺の形を KataGo 相手に攻防練習し、目数損ベースで振り返れる
ローカル Web アプリ。

## 起動

    docker compose up --build

- アプリ: http://localhost:3000
- API: http://localhost:8000/api/health

## 使い方

1. 「棋譜から問題を生成」で公開棋譜(OGS)から問題を自動生成(初回は数分)
2. 問題を選んで出題領域(赤枠)で攻め/守りの攻防
3. 決着後「振り返り」で各手の目数損・最善手 PV・ownership を確認
4. 「統計」でテーマ別の弱点を確認

## 開発

    cd backend && python -m pytest tests/ --cov=app   # backend テスト
    cd frontend && npm test                            # frontend テスト
    npx playwright test                                # E2E(compose 起動が前提)
```

- [ ] **Step 5: ビルド検証**

Run:

```bash
docker compose build
docker compose up -d
sleep 8
curl -s http://localhost:3000/api/health   # nginx プロキシ経由
curl -s -o /dev/null -w "%{http_code}" http://localhost:3000/
docker compose down
```

Expected: health がエンベロープ JSON、`/` が 200。

- [ ] **Step 6: Commit**

```bash
git add frontend/nginx.conf frontend/Dockerfile docker-compose.yml README.md
git commit -m "chore: frontend Docker化とcompose・READMEを整備"
```

---

### Task 15: E2E テスト + 全体検証

**Files:**
- Create: `e2e/package.json`, `e2e/playwright.config.ts`, `e2e/practice-flow.spec.ts`, `e2e/seed.py`

**Interfaces:**
- Consumes: 稼働中の docker compose 一式(Task 14)

- [ ] **Step 1: セットアップ**

```bash
mkdir -p e2e && cd e2e
npm init -y && npm install -D @playwright/test && npx playwright install chromium
```

`e2e/playwright.config.ts`:

```typescript
import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: ".",
  timeout: 180_000,
  use: {
    baseURL: "http://localhost:3000",
    actionTimeout: 120_000,
  },
});
```

- [ ] **Step 2: シードスクリプトを書く**

E2E は問題生成(OGS 依存)ではなく、既知の問題をシードして安定化する。

`e2e/seed.py`(backend コンテナ内で実行する):

```python
"""E2E 用: 左下隅の攻防問題を 1 問シードする。"""
import json
import os

from app import db
from app.sgf.board import sgf_from_moves

MOVES = [("b", "Q16"), ("w", "D16"), ("b", "Q4"), ("w", "D4"),
         ("b", "C6"), ("w", "C8"), ("b", "C3"), ("w", "D3"),
         ("b", "C4"), ("w", "E3")]

conn = db.get_conn(os.environ["DB_PATH"])
if not db.list_problems(conn):
    db.insert_problem(
        conn, sgf=sgf_from_moves(MOVES), region="corner",
        region_coords="0,0,8,8", to_play="b", theme="attack", difficulty=2.0,
        analysis_json=json.dumps({"score_lead": 0.0, "winrate": 0.5,
                                  "candidates": []}),
        source_meta=json.dumps({"source": "seed"}))
print("seeded:", len(db.list_problems(conn)))
```

- [ ] **Step 3: E2E スペックを書く**

`e2e/practice-flow.spec.ts`:

```typescript
import { expect, test } from "@playwright/test";

test("問題選択 → 攻防 → 振り返り", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "問題一覧" })).toBeVisible();

  // シード済み問題を開始
  await page.getByRole("button", { name: /#\d+ 隅の/ }).first().click();
  await expect(page.getByRole("heading", { name: /攻防練習/ })).toBeVisible();

  // 空点に着手(B2 = 出題領域内の空点)し KataGo の評価を待つ
  await page.locator('[data-vertex="B2"]').click();
  await expect(page.locator("ol li").first()).toContainText("B2", {
    timeout: 150_000,
  });

  // 振り返りページで手順と解説要素を確認
  const url = page.url();
  const sessionId = url.split("/practice/")[1];
  await page.goto(`/review/${sessionId}`);
  await expect(page.getByRole("heading", { name: /振り返り/ })).toBeVisible();
  await expect(page.locator("ol li").first()).toContainText("あなた B2");
  await expect(page.locator("svg.board")).toBeVisible();
});
```

- [ ] **Step 4: 実行して検証**

```bash
docker compose up -d --build
sleep 8
docker compose cp e2e/seed.py backend:/tmp/seed.py
docker compose exec backend python /tmp/seed.py
cd e2e && npx playwright test
```

Expected: 1 passed(CPU KataGo のため着手応答に数十秒かかることがある)。失敗したら `docker compose logs backend` で KataGo 起動エラーを確認。

- [ ] **Step 5: カバレッジ最終確認**

```bash
cd backend && python -m pytest tests/ --cov=app --cov-report=term-missing
cd frontend && npm test
```

Expected: backend カバレッジ 80% 以上・全テスト passed。不足があればこの場で未到達分岐のテストを追加する。

- [ ] **Step 6: Commit**

```bash
git add e2e/
git commit -m "test: 練習フローのE2Eテストとシードスクリプトを追加"
```

- [ ] **Step 7: 仕上げ**

`superpowers:finishing-a-development-branch` スキルに従い、全テスト成功を確認して main への統合方針をユーザーに確認する。

---

## Self-Review 済みの注意点(実装者向け)

- KataGo の設定 `reportAnalysisWinratesAs = BLACK` を外すと judge の符号が壊れる。変更禁止。
- KATAGO_URL / MODEL_URL は将来 404 になり得る。ビルド失敗時は GitHub releases / katagotraining.org で現行 URL に差し替える(タスク 11 参照)。
- OGS API のレスポンス形状(`players.black.ranking`)が変わった場合は fetcher のテストのモックも実物に合わせて更新すること。








