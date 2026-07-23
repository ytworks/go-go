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
    assert listed["data"]["total"] == 1
    assert listed["data"]["items"][0]["id"] == pid
    assert listed["data"]["items"][0]["analysis"]["score_lead"] == 2.0
    missing = client.get("/api/problems/999")
    assert missing.status_code == 404
    assert missing.json()["success"] is False


def test_list_problems_paging_params():
    client = setup_app()
    for _ in range(3):
        seed_problem(client)
    res = client.get("/api/problems?limit=2&offset=2").json()
    assert res["data"]["total"] == 3
    assert len(res["data"]["items"]) == 1
    # seed_problem は difficulty 2.0 → medium 帯
    assert client.get("/api/problems?band=medium").json()["data"]["total"] == 3
    assert client.get("/api/problems?band=hard").json()["data"]["total"] == 0


def test_session_flow_start_state_move_finish_review():
    client = setup_app()
    pid = seed_problem(client)
    started = client.post("/api/sessions", json={"problem_id": pid}).json()
    sid = started["data"]["session_id"]

    # 状態取得(リロード復元用)
    state = client.get(f"/api/sessions/{sid}").json()
    assert state["success"] is True
    assert state["data"]["problem"]["id"] == pid
    assert state["data"]["finished"] is False

    moved = client.post(f"/api/sessions/{sid}/moves",
                        json={"move": "C3"}).json()
    assert moved["success"] is True
    assert moved["data"]["engine_move"] == "D5"
    # 練習中のレスポンスに評価情報は含まれない
    assert "user_move" not in moved["data"]
    assert "score_lead" not in moved["data"]
    assert {"vertex": "C3", "color": "b"} in moved["data"]["stones"]

    # 手動終了 → 振り返り
    finished = client.post(f"/api/sessions/{sid}/finish").json()
    assert finished["success"] is True
    assert finished["data"]["verdict"] in ("best", "ok", "bad")
    review = client.get(f"/api/sessions/{sid}/review").json()
    assert review["data"]["problem"]["id"] == pid
    assert len(review["data"]["moves"]) == 2
    assert "point_loss" in review["data"]["moves"][0]


def test_random_problem_endpoint():
    client = setup_app()
    pid = seed_problem(client)
    res = client.get("/api/problems/random").json()
    assert res["success"] is True
    assert res["data"]["id"] == pid
    # exclude で唯一の問題を除外しても、他が無ければその問題を返す(空よりまし)
    res2 = client.get(f"/api/problems/random?exclude={pid}").json()
    assert res2["data"]["id"] == pid
    # 問題ゼロなら 404
    empty = setup_app()
    assert empty.get("/api/problems/random").status_code == 404


def test_session_history_endpoint_lists_sessions():
    client = setup_app()
    pid = seed_problem(client)
    sid = client.post("/api/sessions",
                      json={"problem_id": pid}).json()["data"]["session_id"]
    client.post(f"/api/sessions/{sid}/finish")
    history = client.get("/api/sessions").json()
    assert history["success"] is True
    assert history["data"][0]["id"] == sid
    assert history["data"][0]["verdict"] is not None
    assert history["data"][0]["theme"] == "attack"


def test_session_state_404_for_unknown_id():
    client = setup_app()
    assert client.get("/api/sessions/999").status_code == 404
    assert client.post("/api/sessions/999/finish").status_code == 404


def test_illegal_move_from_engine_returns_400():
    from app.katago.protocol import KatagoError

    class IllegalEngine:
        def analyze(self, moves, *, max_visits, include_ownership=False):
            raise KatagoError("illegal move")

    client = setup_app()
    pid = seed_problem(client)
    app.state.service = PracticeService(app.state.conn, IllegalEngine())
    sid = client.post("/api/sessions",
                      json={"problem_id": pid}).json()["data"]["session_id"]
    res = client.post(f"/api/sessions/{sid}/moves", json={"move": "A1"})
    assert res.status_code == 400
    assert res.json()["success"] is False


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


def test_stats_timeseries_endpoint_returns_envelope():
    client = setup_app()
    pid = seed_problem(client)
    sid = db.insert_session(app.state.conn, pid)
    db.finish_session(app.state.conn, sid, total_loss=1.5, verdict="best")
    res = client.get("/api/stats/timeseries").json()
    assert res["success"] is True
    assert len(res["data"]) == 1
    row = res["data"][0]
    assert row["theme"] == "attack"
    assert row["attempts"] == 1
    assert row["avg_loss"] == 1.5
    assert row["best_rate"] == 1.0
    assert "day" in row


def test_generate_status_reports_idle():
    client = setup_app()
    res = client.get("/api/problems/generate/status").json()
    assert res["data"] == {"running": False, "stored": None, "error": None}


def test_analyze_variation_endpoint_returns_analysis():
    client = setup_app()
    pid = seed_problem(client)
    sid = client.post("/api/sessions", json={"problem_id": pid}) \
        .json()["data"]["session_id"]
    res = client.post(f"/api/sessions/{sid}/analyze",
                      json={"base_index": 0, "branch": ["C3"]})
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is True
    assert body["data"]["candidates"][0]["move"] == "D5"
    assert body["data"]["score_lead"] == 1.0


def test_analyze_variation_endpoint_rejects_occupied_vertex():
    client = setup_app()
    pid = seed_problem(client)
    sid = client.post("/api/sessions", json={"problem_id": pid}) \
        .json()["data"]["session_id"]
    res = client.post(f"/api/sessions/{sid}/analyze",
                      json={"base_index": 0, "branch": ["Q16"]})
    assert res.status_code == 400
    assert res.json()["success"] is False


def test_analyze_variation_endpoint_404_for_unknown_session():
    client = setup_app()
    res = client.post("/api/sessions/999/analyze",
                      json={"base_index": 0, "branch": ["C3"]})
    assert res.status_code == 404
