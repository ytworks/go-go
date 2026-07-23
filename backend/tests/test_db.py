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


def test_list_problems_supports_paging_and_difficulty_band():
    conn = make_conn()
    for i, diff in enumerate([0.5, 1.5, 3.0, 2.0, 0.2]):
        db.insert_problem(conn, sgf="(;)", region="corner",
                          region_coords="0,0,8,8", to_play="b",
                          theme="attack", difficulty=diff,
                          analysis_json="{}", source_meta=f'{{"i":{i}}}')
    assert db.count_problems(conn) == 5
    page1 = db.list_problems(conn, limit=2, offset=0)
    page2 = db.list_problems(conn, limit=2, offset=2)
    assert len(page1) == 2 and len(page2) == 2
    assert page1[0]["id"] != page2[0]["id"]
    # 難易度帯: easy(<1.0) / medium(1.0-2.5未満) / hard(>=2.5)
    assert db.count_problems(conn, band="easy") == 2
    assert db.count_problems(conn, band="medium") == 2
    assert db.count_problems(conn, band="hard") == 1
    hard = db.list_problems(conn, band="hard")
    assert hard[0]["difficulty"] == 3.0


def test_list_sessions_returns_history_with_problem_info():
    conn = make_conn()
    pid = db.insert_problem(conn, sgf="(;)", region="corner", region_coords="0,0,8,8",
                            to_play="b", theme="attack", difficulty=1.5,
                            analysis_json="{}", source_meta="{}")
    sid1 = db.insert_session(conn, pid)
    sid2 = db.insert_session(conn, pid)
    db.finish_session(conn, sid1, total_loss=2.0, verdict="ok")
    rows = db.list_sessions(conn)
    assert [r["id"] for r in rows] == [sid2, sid1]  # 新しい順
    finished = next(r for r in rows if r["id"] == sid1)
    assert finished["verdict"] == "ok"
    assert finished["region"] == "corner"
    assert finished["theme"] == "attack"


def _finish_at(conn, session_id: int, finished_at: str) -> None:
    conn.execute("UPDATE sessions SET finished_at = ? WHERE id = ?",
                 (finished_at, session_id))
    conn.commit()


def test_stats_timeseries_groups_by_day_and_theme():
    conn = make_conn()
    pid_attack = db.insert_problem(
        conn, sgf="(;)", region="corner", region_coords="0,0,8,8",
        to_play="b", theme="attack", difficulty=1.0,
        analysis_json="{}", source_meta="{}")
    pid_defense = db.insert_problem(
        conn, sgf="(;)", region="side", region_coords="6,0,12,5",
        to_play="w", theme="defense", difficulty=1.0,
        analysis_json="{}", source_meta="{}")
    # 1日目: 攻め2局 (best 1.0 / bad 3.0)
    for verdict, loss in [("best", 1.0), ("bad", 3.0)]:
        sid = db.insert_session(conn, pid_attack)
        db.finish_session(conn, sid, total_loss=loss, verdict=verdict)
        _finish_at(conn, sid, "2026-07-01 12:00:00")
    # 2日目: 守り1局 (best 0.5)
    sid = db.insert_session(conn, pid_defense)
    db.finish_session(conn, sid, total_loss=0.5, verdict="best")
    _finish_at(conn, sid, "2026-07-02 12:00:00")
    # 未完了セッションは除外される
    db.insert_session(conn, pid_attack)

    rows = db.stats_timeseries(conn)
    assert len(rows) == 2
    day1 = next(r for r in rows if r["theme"] == "attack")
    assert day1["attempts"] == 2
    assert day1["avg_loss"] == 2.0
    assert day1["best_rate"] == 0.5
    day2 = next(r for r in rows if r["theme"] == "defense")
    assert day2["attempts"] == 1
    assert day2["avg_loss"] == 0.5
    assert day2["best_rate"] == 1.0
    assert day1["day"] < day2["day"]
    assert rows == sorted(rows, key=lambda r: r["day"])


def test_stats_timeseries_empty_when_no_finished_sessions():
    conn = make_conn()
    assert db.stats_timeseries(conn) == []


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
