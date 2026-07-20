"""OGS 公開 API から高段者の 19 路対局 SGF を取得する。

OGS には全対局の一覧 API がないため、レート上位プレイヤーを列挙し、
各プレイヤーの最近の対局から条件(19 路・レート対局・両者有段)を
満たすものを集める。
"""
import logging
import sqlite3

import httpx

from app import db

logger = logging.getLogger(__name__)

MIN_RANKING = 30  # OGS ranking 30 = 1d。上位レート勢の対局なので実質高段戦
_TOP_PLAYERS = 20
_GAMES_PER_PLAYER = 30


def _is_strong_19x19(game: dict) -> bool:
    if game.get("width", 0) != 19 or game.get("height", 0) != 19:
        return False
    if not game.get("ranked", False):
        return False
    players = game.get("players", {})
    rankings = [players.get(side, {}).get("ranking") or 0
                for side in ("black", "white")]
    return min(rankings) >= MIN_RANKING


def _fetch_top_player_ids(client: httpx.Client) -> list[int]:
    res = client.get("/api/v1/players/", params={
        "ordering": "-rating", "page_size": _TOP_PLAYERS,
    })
    res.raise_for_status()
    return [p["id"] for p in res.json().get("results", [])
            if (p.get("ranking") or 0) >= MIN_RANKING]


def fetch_strong_game_ids(client: httpx.Client, *, limit: int) -> list[int]:
    ids: list[int] = []
    seen: set[int] = set()
    for player_id in _fetch_top_player_ids(client):
        if len(ids) >= limit:
            break
        try:
            res = client.get(f"/api/v1/players/{player_id}/games/", params={
                "ordering": "-ended", "page_size": _GAMES_PER_PLAYER,
            })
            res.raise_for_status()
        except httpx.HTTPError as exc:
            logger.warning("failed to list games of player %s: %s",
                           player_id, exc)
            continue
        for game in res.json().get("results", []):
            if game["id"] in seen or not _is_strong_19x19(game):
                continue
            seen.add(game["id"])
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
