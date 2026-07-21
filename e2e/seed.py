"""E2E 用: 左下隅の攻防問題を 1 問シードする(backend コンテナ内で実行)。"""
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
        analysis_json=json.dumps({
            "score_lead": 0.0, "winrate": 0.5,
            "candidates": [
                {"move": "C2", "score_lead": 0.0, "winrate": 0.5,
                 "visits": 50, "pv": ["C2", "B2"]},
                {"move": "F3", "score_lead": -1.5, "winrate": 0.45,
                 "visits": 20, "pv": ["F3"]},
            ],
            "ownership": None}),
        source_meta=json.dumps({"source": "seed"}))
print("problems:", len(db.list_problems(conn)))
