import numpy as np

from color_bauble.caps import opening_theta, require_cap
from color_bauble.meshes import hemisphere_channel_mesh
from color_bauble.viewshape import view_shells


def _cap_mesh(cap_id: str, radius: float = 45.0):
    n_theta, n_phi = 12, 20
    outer = np.full((n_theta, n_phi), radius)
    inner = np.full((n_theta, n_phi), radius - 1.6)
    profile = require_cap(cap_id)
    return hemisphere_channel_mesh(
        inner,
        outer,
        theta_min=opening_theta(radius, profile),
        theta_max=np.pi / 2,
        center_z=0.0,
        flange_width=2.2,
        flange_drop=2.0,
        cap=True,
        cap_id=cap_id,
    )


def _mouth_radius(mesh) -> float:
    z = mesh.vertices[:, 2]
    top = mesh.vertices[z > mesh.bounds[1, 2] - 0.3]
    return float(np.min(np.hypot(top[:, 0], top[:, 1])))


def test_mini_light_cap_is_open_for_the_bulb_and_closed_as_a_solid():
    mesh = _cap_mesh("mini-8.2")
    assert mesh.is_watertight
    assert mesh.bounds[1, 2] > 45
    # Seat is 8.6 mm across, so the mouth radius is 4.3 mm. The bulb passage is narrower.
    assert abs(_mouth_radius(mesh) - 4.3) < 0.25


def test_e10_opening_is_wider_than_the_mini_socket():
    mini = _mouth_radius(_cap_mesh("mini-8.2"))
    candle = _mouth_radius(_cap_mesh("e10"))
    assert candle > mini + 2
    assert abs(candle - 6.65) < 0.25


def test_view_follows_the_selected_light():
    mini = view_shells(90, "mini-8.2")
    candle = view_shells(90, "e10")
    assert mini["cap"] == "mini-8.2"
    assert candle["cap"] == "e10"

    def mouth(part):
        positions = part["positions"]
        # Assembly frame: the cap is along +Y.
        top = positions[positions[:, 1] > positions[:, 1].max() - 0.3]
        return float(np.min(np.hypot(top[:, 0], top[:, 2])))

    by_mini = next(part for part in mini["parts"] if part["name"] == "top")
    by_candle = next(part for part in candle["parts"] if part["name"] == "top")
    assert mouth(by_candle) > mouth(by_mini) + 2
