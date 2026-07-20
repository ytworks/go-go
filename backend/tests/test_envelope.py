from app.envelope import ok, err


def test_ok_wraps_data_in_success_envelope():
    # Arrange / Act
    result = ok({"x": 1})
    # Assert
    assert result == {"success": True, "data": {"x": 1}, "error": None}


def test_err_wraps_message_in_failure_envelope():
    result = err("boom")
    assert result == {"success": False, "data": None, "error": "boom"}
