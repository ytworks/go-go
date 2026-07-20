import json

from app import db
from app.problems import seed


def make_problem_row(conn) -> int:
    return db.insert_problem(
        conn, sgf="(;GM[1]SZ[19];B[pd])", region="corner",
        region_coords="0,0,8,8", to_play="b", theme="attack", difficulty=1.2,
        analysis_json=json.dumps({"score_lead": 1.0, "winrate": 0.5,
                                  "candidates": [], "ownership": None}),
        source_meta=json.dumps({"source": "ogs", "external_id": "42"}))


def test_export_and_import_roundtrip(tmp_path):
    src = db.get_conn(":memory:")
    make_problem_row(src)
    path = tmp_path / "problems_seed.json.gz"
    exported = seed.export_problems(src, str(path))
    assert exported == 1

    dst = db.get_conn(":memory:")
    imported = seed.import_problems(dst, str(path))
    assert imported == 1
    problems = db.list_problems(dst)
    assert problems[0]["region"] == "corner"
    assert problems[0]["difficulty"] == 1.2


def test_import_skips_when_problems_already_exist(tmp_path):
    src = db.get_conn(":memory:")
    make_problem_row(src)
    path = tmp_path / "problems_seed.json.gz"
    seed.export_problems(src, str(path))

    dst = db.get_conn(":memory:")
    make_problem_row(dst)  # 既にデータあり
    assert seed.import_problems(dst, str(path)) == 0
    assert len(db.list_problems(dst)) == 1


def test_import_missing_file_is_noop(tmp_path):
    conn = db.get_conn(":memory:")
    assert seed.import_problems(conn, str(tmp_path / "none.json.gz")) == 0
