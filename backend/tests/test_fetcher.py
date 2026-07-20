import httpx

from app import db
from app.sgf import fetcher

GAMES_PAGE = {
    "results": [
        {"id": 101, "players": {"black": {"ranking": 38},
                                "white": {"ranking": 37}}},
        {"id": 102, "players": {"black": {"ranking": 30},
                                "white": {"ranking": 38}}},  # 弱い方が除外基準
    ]
}


def make_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler),
                        base_url="https://online-go.com")


def test_fetch_strong_game_ids_filters_by_rank():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/games/"
        return httpx.Response(200, json=GAMES_PAGE)

    client = make_client(handler)
    ids = fetcher.fetch_strong_game_ids(client, limit=10)
    assert ids == [101]


def test_fetch_and_store_saves_sgf_and_skips_failures():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/games/":
            return httpx.Response(200, json=GAMES_PAGE)
        if request.url.path == "/api/v1/games/101/sgf/":
            return httpx.Response(200, text="(;GM[1]SZ[19];B[pd])")
        return httpx.Response(404)

    conn = db.get_conn(":memory:")
    client = make_client(handler)
    stored = fetcher.fetch_and_store(conn, client, limit=10)
    assert stored == 1
    games = db.list_source_games(conn)
    assert games[0]["external_id"] == "101"
    # 再実行しても重複保存しない
    assert fetcher.fetch_and_store(conn, client, limit=10) == 0
