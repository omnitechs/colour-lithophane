import io
import json

from color_bauble.telemetry import emit


def test_log_line_drops_unknown_fields_and_newlines(monkeypatch):
    buffer = io.StringIO()
    monkeypatch.setattr("sys.stderr", buffer)
    emit(
        "color_bauble.generate.failed",
        "abc",
        {"error.type": "internal\nFORGED", "photograph": "secret-bytes", "filename": "a\r\nb.jpg"},
        body="failed\nagain",
    )
    record = json.loads(buffer.getvalue())
    assert record["event_name"] == "color_bauble.generate.failed"
    assert "\n" not in record["body"]
    assert "photograph" not in record["attributes"]
    assert "filename" not in record["attributes"]
    assert "\n" not in record["attributes"]["error.type"]
