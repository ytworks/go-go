"""問題データセットのエクスポート/インポート。

同梱データセット(problems_seed.json.gz)を初回起動時に空の DB へ取り込む。
"""
import gzip
import json
import logging
import os
import sqlite3

from app import db

logger = logging.getLogger(__name__)

_FIELDS = ("sgf", "region", "region_coords", "to_play", "theme",
           "difficulty", "analysis_json", "source_meta")


def export_problems(conn: sqlite3.Connection, path: str) -> int:
    rows = [{k: p[k] for k in _FIELDS} for p in db.list_problems(conn)]
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)
    return len(rows)


def import_problems(conn: sqlite3.Connection, path: str) -> int:
    """problems テーブルが空のときだけシードを取り込む。"""
    if db.list_problems(conn):
        return 0
    if not os.path.exists(path):
        logger.info("seed dataset not found at %s", path)
        return 0
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            rows = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("failed to load seed dataset %s: %s", path, exc)
        return 0
    imported = 0
    for row in rows:
        try:
            db.insert_problem(conn, **{k: row[k] for k in _FIELDS})
        except (KeyError, sqlite3.Error) as exc:
            logger.warning("skip malformed seed row: %s", exc)
            continue
        imported += 1
    logger.info("imported %d seed problems", imported)
    return imported
