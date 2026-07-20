import pytest

from app.sgf.board import gtp_from_rc, rc_from_gtp, moves_from_sgf, sgf_from_moves


def test_gtp_from_rc_skips_letter_i():
    assert gtp_from_rc(0, 0) == "A1"
    assert gtp_from_rc(15, 15) == "Q16"
    assert gtp_from_rc(18, 18) == "T19"
    assert gtp_from_rc(0, 8) == "J1"  # I を飛ばす


def test_rc_from_gtp_roundtrip():
    for rc in [(0, 0), (15, 15), (3, 8), (18, 18)]:
        assert rc_from_gtp(gtp_from_rc(*rc)) == rc


def test_rc_from_gtp_rejects_pass():
    with pytest.raises(ValueError):
        rc_from_gtp("pass")


def test_moves_from_sgf_extracts_colors_and_vertices():
    sgf = "(;GM[1]FF[4]SZ[19];B[pd];W[dp];B[tt])"  # tt = pass (SZ<=19)
    moves = moves_from_sgf(sgf)
    assert moves[0] == ("b", "Q16")
    assert moves[1] == ("w", "D4")
    assert moves[2] == ("b", "pass")


def test_moves_from_sgf_rejects_broken_sgf():
    with pytest.raises(ValueError):
        moves_from_sgf("not an sgf")


def test_sgf_from_moves_roundtrip():
    moves = [("b", "Q16"), ("w", "D4"), ("b", "pass")]
    assert moves_from_sgf(sgf_from_moves(moves)) == moves
