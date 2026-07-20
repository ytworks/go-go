import httpx

from app import db
from app.sgf import fetcher

PLAYERS_PAGE = {
    "results": [
        {"id": 9001, "ranking": 38.2},
        {"id": 9002, "ranking": 20.0},  # 段位不足で除外
    ]
}

PLAYER_GAMES_PAGE = {
    "results": [
        {"id": 101, "width": 19, "height": 19, "ranked": True,
         "players": {"black": {"ranking": 38.0},
                     "white": {"ranking": 37.1}}},
        {"id": 102, "width": 19, "height": 19, "ranked": True,
         "players": {"black": {"ranking": 10.0},
                     "white": {"ranking": 38.0}}},  # 弱い方が除外基準
        {"id": 103, "width": 9, "height": 9, "ranked": True,
         "players": {"black": {"ranking": 38.0},
                     "white": {"ranking": 38.0}}},  # 9 路は除外
    ]
}


def make_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler),
                        base_url="https://online-go.com")


def full_handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/api/v1/players/":
        return httpx.Response(200, json=PLAYERS_PAGE)
    if request.url.path == "/api/v1/players/9001/games/":
        return httpx.Response(200, json=PLAYER_GAMES_PAGE)
    if request.url.path == "/api/v1/games/101/sgf/":
        return httpx.Response(200, text="(;GM[1]SZ[19];B[pd])")
    return httpx.Response(404)


def test_fetch_strong_game_ids_filters_by_rank_and_size():
    client = make_client(full_handler)
    ids = fetcher.fetch_strong_game_ids(client, limit=10)
    assert ids == [101]


def test_fetch_strong_game_ids_follows_pagination():
    page2_games = {
        "results": [
            {"id": 201, "width": 19, "height": 19, "ranked": True,
             "players": {"black": {"ranking": 38.0},
                         "white": {"ranking": 37.0}}},
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/players/":
            return httpx.Response(200, json={
                "results": [{"id": 9001, "ranking": 38.2}]})
        if request.url.path == "/api/v1/players/9001/games/":
            page = request.url.params.get("page", "1")
            if page == "1":
                return httpx.Response(200, json={
                    **PLAYER_GAMES_PAGE, "next": "…page=2"})
            return httpx.Response(200, json=page2_games)
        return httpx.Response(404)

    client = make_client(handler)
    ids = fetcher.fetch_strong_game_ids(client, limit=10)
    assert ids == [101, 201]  # 2 ページ目まで辿る


def test_fetch_and_store_saves_sgf_and_skips_failures():
    conn = db.get_conn(":memory:")
    client = make_client(full_handler)
    stored = fetcher.fetch_and_store(conn, client, limit=10)
    assert stored == 1
    games = db.list_source_games(conn)
    assert games[0]["external_id"] == "101"
    # 再実行しても重複保存しない
    assert fetcher.fetch_and_store(conn, client, limit=10) == 0
