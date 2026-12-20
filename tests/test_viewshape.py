import base64

import numpy as np
import trimesh

from color_bauble.api import app
from color_bauble.viewshape import view_shells
from fastapi.testclient import TestClient


def _mesh(part: dict) -> trimesh.Trimesh:
    faces = part["indices"].reshape(-1, 3)
    return trimesh.Trimesh(vertices=part["positions"], faces=faces, process=False)


def test_view_shells_are_the_ornament_with_a_cap_hole():
    built = view_shells(90)
    assert built["frame"] == "y-up-z-front-mm"
    by_name = {part["name"]: part for part in built["parts"]}
    top, bottom = _mesh(by_name["top"]), _mesh(by_name["bottom"])
    assert top.is_watertight
    assert bottom.is_watertight
    radius = built["radius_mm"]
    assert top.bounds[1, 1] > radius + 4
    # The front of the ball carries the photograph. The hanger does not.
    front = by_name["top"]["positions"][:, 2] > radius * 0.85
    assert np.any(by_name["top"]["photo"][front] == 1)
    cap = by_name["top"]["positions"][:, 1] > radius + 4
    assert np.all(by_name["top"]["photo"][cap] == 0)
    assert np.any(by_name["bottom"]["photo"] == 1)


def test_shape_endpoint_returns_little_endian_shells():
    client = TestClient(app)
    response = client.get("/api/shape", params={"diameter_mm": 80})
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["radius_mm"] == 40
    positions = np.frombuffer(base64.b64decode(payload["parts"][0]["positions"]), dtype="<f4")
    assert positions.size > 100
    assert "traceback" not in response.text.lower()
    bad = client.get("/api/shape", params={"diameter_mm": 10})
    assert bad.status_code == 400
    assert "Traceback" not in bad.text
    unknown = client.get("/api/shape", params={"cap": "no-such-lamp"})
    assert unknown.status_code == 400
