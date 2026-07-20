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
_PLAYERS_PAGE_SIZE = 100
_MAX_PLAYER_PAGES = 20     # レート上位 2000 人まで走査
_GAMES_PAGE_SIZE = 50
_MAX_PAGES_PER_PLAYER = 10 # 1 人あたり最大 500 対局まで遡る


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
    ids: list[int] = []
    for page in range(1, _MAX_PLAYER_PAGES + 1):
        res = client.get("/api/v1/players/", params={
            "ordering": "-rating", "page_size": _PLAYERS_PAGE_SIZE,
            "page": page,
        })
        res.raise_for_status()
        payload = res.json()
        ids.extend(p["id"] for p in payload.get("results", [])
                   if (p.get("ranking") or 0) >= MIN_RANKING)
        if not payload.get("next"):
            break
    return ids


def _player_game_pages(client: httpx.Client, player_id: int):
    """プレイヤーの対局一覧をページ順に yield する(上限 _MAX_PAGES_PER_PLAYER)。"""
    for page in range(1, _MAX_PAGES_PER_PLAYER + 1):
        try:
            res = client.get(f"/api/v1/players/{player_id}/games/", params={
                "ordering": "-ended", "page_size": _GAMES_PAGE_SIZE,
                "page": page,
            })
            res.raise_for_status()
        except httpx.HTTPError as exc:
            logger.warning("failed to list games of player %s page %s: %s",
                           player_id, page, exc)
            return
        payload = res.json()
        yield payload.get("results", [])
        if not payload.get("next"):
            return


def fetch_strong_game_ids(client: httpx.Client, *, limit: int,
                          exclude: frozenset[str] = frozenset()) -> list[int]:
    """条件を満たす新規対局 id を limit 件まで集める。

    exclude(取得済み external_id 群)に含まれる対局は数えずに読み飛ばし、
    ページを深掘りして常に「新規」を limit 件返す。
    """
    ids: list[int] = []
    seen: set[int] = set()
    for player_id in _fetch_top_player_ids(client):
        if len(ids) >= limit:
            break
        for games in _player_game_pages(client, player_id):
            for game in games:
                if (game["id"] in seen or str(game["id"]) in exclude
                        or not _is_strong_19x19(game)):
                    continue
                seen.add(game["id"])
                ids.append(game["id"])
                if len(ids) >= limit:
                    break
            if len(ids) >= limit:
                break
    return ids


def fetch_game_sgf(client: httpx.Client, game_id: int) -> str:
    res = client.get(f"/api/v1/games/{game_id}/sgf/")
    res.raise_for_status()
    return res.text


def fetch_and_store(conn: sqlite3.Connection, client: httpx.Client, *,
                    limit: int) -> int:
    exclude = frozenset(g["external_id"] for g in db.list_source_games(conn))
    try:
        game_ids = fetch_strong_game_ids(client, limit=limit,
                                         exclude=exclude)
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
