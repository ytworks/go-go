from app.sessions.judge import point_loss, verdict_for_loss


def test_verdict_thresholds():
    assert verdict_for_loss(0.9) == "best"
    assert verdict_for_loss(1.0) == "ok"
    assert verdict_for_loss(2.9) == "ok"
    assert verdict_for_loss(3.0) == "bad"


def test_point_loss_black_mover():
    # 黒視点 scoreLead が 2.0 → 0.5 に下がった = 黒が 1.5 目損
    assert point_loss(2.0, 0.5, "b") == 1.5


def test_point_loss_white_mover():
    # 黒視点 scoreLead が -1.0 → 1.0 に上がった = 白が 2.0 目損
    assert point_loss(-1.0, 1.0, "w") == 2.0


def test_point_loss_clamps_negative_to_zero():
    assert point_loss(1.0, 2.0, "b") == 0.0  # 良くなった場合は損 0
