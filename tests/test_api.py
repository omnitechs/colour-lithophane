import io
import json
import xml.etree.ElementTree as ET
import zipfile

from fastapi.testclient import TestClient
from PIL import Image

from color_bauble.api import app
from color_bauble.calibration import new_profile
from color_bauble.patterns import solid


def _png_bytes() -> bytes:
    image = Image.fromarray(solid((40, 70, 210), 32), "RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_health_and_defaults_say_uncalibrated():
    client = TestClient(app)
    assert client.get("/api/health").json()["status"] == "ok"
    defaults = client.get("/api/defaults").json()
    assert "UNCALIBRATED" in defaults["color_status"]
    assert defaults["hardware"]["printer"] == "Bambu Lab P1S"


def test_calibration_download_keeps_the_four_filaments_in_one_print_object(monkeypatch):
    # The two real recipes exercise all four materials without building a full-size target for the transport test.
    profile = new_profile()
    profile["patches"] = [patch for patch in profile["patches"] if patch["id"] in {"C0_M0_Y0_W0", "C1_M1_Y1_W2"}]
    monkeypatch.setattr("color_bauble.api.new_profile", lambda **_: profile)
    response = TestClient(app).post("/api/calibration/target")
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as target:
        assert {"C.stl", "M.stl", "Y.stl", "W.stl"} <= set(target.namelist())
        assert json.loads(target.read("calibration-profile.json"))["status"] == "uncalibrated"
        assert json.loads(target.read("plate-layout.json"))["frame"]["material"] == "W"
        with zipfile.ZipFile(io.BytesIO(target.read("calibration-target.3mf"))) as model:
            root = ET.fromstring(model.read("3D/3dmodel.model"))
    objects = {obj.get("id"): obj for obj in root.findall("{*}resources/{*}object")}
    item, = root.findall("{*}build/{*}item")
    parts = [objects[part.attrib["objectid"]] for part in objects[item.attrib["objectid"]].findall("{*}components/{*}component")]
    assert [(part.get("name"), part.get("pindex")) for part in parts] == list(zip("CMYW", "0123"))


def test_calibration_export_failure_returns_a_trace_reference(monkeypatch, capsys):
    def failed_export(profile):
        raise ValueError("internal mesh details")

    monkeypatch.setattr("color_bauble.api.export_calibration_target", failed_export)
    response = TestClient(app).post("/api/calibration/target")
    assert response.status_code == 500
    assert response.headers["X-Trace-Id"] in response.json()["detail"]
    assert "internal mesh details" not in response.text
    event = json.loads(capsys.readouterr().err)
    assert event["event_name"] == "color_bauble.calibration.target_failed"
    assert event["trace_id"] == response.headers["X-Trace-Id"]


def test_generate_returns_a_zip_and_hides_tracebacks():
    client = TestClient(app)
    response = client.post(
        "/api/generate",
        files={"image": ("blue.png", _png_bytes(), "image/png")},
        data={
            "diameter_mm": "70",
            "nozzle_mm": "0.4",
            "layer_height_mm": "0.2",
            "match_mode": "fast",
            "grid_n": "18",
            "max_shell_mm": "1.2",
            "text": "Our First Christmas",
        },
    )
    assert response.status_code == 200, response.text
    assert response.content[:2] == b"PK"
    assert "traceback" not in response.text.lower()
    bad = client.post(
        "/api/generate",
        files={"image": ("blue.png", _png_bytes(), "image/png")},
        data={"clearance_mm": "2", "grid_n": "12", "match_mode": "fast"},
    )
    assert bad.status_code == 400
    assert "Traceback" not in bad.text
