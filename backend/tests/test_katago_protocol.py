import pytest

from app.katago.protocol import (Analysis, KatagoError, MoveCandidate,
                                 build_query, parse_response)


def test_build_query_shapes_analysis_request():
    query = build_query("q1", [("b", "Q16"), ("w", "D4")], max_visits=50,
                        include_ownership=True)
    assert query["id"] == "q1"
    assert query["moves"] == [["B", "Q16"], ["W", "D4"]]
    assert query["rules"] == "japanese"
    assert query["komi"] == 7.5
    assert query["boardXSize"] == 19 and query["boardYSize"] == 19
    assert query["maxVisits"] == 50
    assert query["includeOwnership"] is True


def test_parse_response_extracts_root_and_candidates():
    raw = {
        "id": "q1",
        "rootInfo": {"scoreLead": 3.2, "winrate": 0.61},
        "moveInfos": [
            {"move": "Q16", "scoreLead": 3.5, "winrate": 0.62,
             "visits": 30, "pv": ["Q16", "R14"]},
            {"move": "D4", "scoreLead": 1.0, "winrate": 0.55,
             "visits": 10, "pv": ["D4"]},
        ],
        "ownership": [0.1, -0.2],
    }
    analysis = parse_response(raw)
    assert analysis.score_lead == 3.2
    assert analysis.candidates[0] == MoveCandidate(
        move="Q16", score_lead=3.5, winrate=0.62, visits=30, pv=("Q16", "R14"))
    assert analysis.ownership == (0.1, -0.2)


def test_parse_response_without_ownership_sets_none():
    raw = {"id": "q", "rootInfo": {"scoreLead": 0.0, "winrate": 0.5},
           "moveInfos": []}
    assert parse_response(raw).ownership is None


def test_parse_response_raises_on_engine_error():
    with pytest.raises(KatagoError):
        parse_response({"id": "q", "error": "illegal move"})
