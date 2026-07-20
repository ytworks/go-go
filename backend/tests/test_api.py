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
