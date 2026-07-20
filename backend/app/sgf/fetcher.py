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
