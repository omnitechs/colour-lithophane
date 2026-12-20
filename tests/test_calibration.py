import json

import numpy as np
import pytest
from scipy.ndimage import label

from color_bauble.calibration import (
    build_calibration_plate,
    calibration_recipes,
    measure_photograph,
    new_profile,
    synthetic_backlit_photo,
)


def test_new_profile_has_no_invented_colors():
    profile = new_profile()
    assert profile["status"] == "uncalibrated"
    assert all(patch["rgb"] is None for patch in profile["patches"])
    assert any(patch["id"] == "C0_M0_Y0_W0" for patch in profile["patches"])


def test_recipe_set_is_smaller_than_a_full_factorial():
    recipes = calibration_recipes()
    assert len(recipes) < 120
    assert len(recipes) > 40


def test_frame_connects_the_swatches_without_changing_the_optical_stack(monkeypatch):
    profile = new_profile(layer_height_mm=0.2)
    # Read the material voxels supplied to the existing mesh builder.
    monkeypatch.setattr("color_bauble.calibration.occupancy_meshes", lambda grids, **_: grids)
    channels, plate = build_calibration_plate(profile, patch_mm=2.0, gap_mm=0.6)
    occupancy = sum(grid.astype(np.uint8) for grid in channels.values())
    assert occupancy.max() == 1
    assert label(occupancy > 0)[1] == 1

    pitch = plate["pitch_mm"]
    cells = round(plate["patch_mm"] / pitch)
    for patch, recipe in zip(plate["patches"], profile["patches"], strict=True):
        x, y = (round(center / pitch - cells / 2) for center in patch["center_mm"])
        skin = min(1, recipe["w"])
        layers = "W" * skin + "C" * recipe["c"] + "M" * recipe["m"] + "Y" * recipe["y"] + "W" * (recipe["w"] - skin)
        for channel, grid in channels.items():
            expected = np.array([index < len(layers) and layers[index] == channel for index in range(grid.shape[2])])
            assert (grid[x:x + cells, y:y + cells] == expected).all()
    first_column = round(plate["patches"][0]["center_mm"][0] / pitch)
    assert not channels["W"][first_column, 0].any()
    assert channels["W"][0, 0, 0] and channels["W"][-1, 0, 0]


def test_manual_corners_recover_encoded_patch_colors():
    profile = new_profile(layer_height_mm=0.2)
    _meshes, plate = build_calibration_plate(profile, patch_mm=8, gap_mm=1.4, columns=10)
    photo = synthetic_backlit_photo(plate)
    corners = [[x * 4, y * 4] for x, y in plate["corners_mm"]]
    updated = measure_photograph(profile, photo, corners, plate=plate)
    encoded = {patch["id"]: patch["_test_rgb"] for patch in plate["patches"]}
    checked = 0
    for patch in updated["patches"]:
        expected = np.array(encoded[patch["id"]], dtype=np.float64) / 255.0
        # The clear hole is balanced against itself and is not a unique swatch check.
        if patch["id"] == "C0_M0_Y0_W0":
            continue
        assert patch["rgb"] is not None
        assert np.allclose(patch["rgb"], expected, atol=0.04)
        checked += 1
    assert checked > 8
    assert updated["status"] == "measured"
    json.dumps(updated)


@pytest.mark.parametrize("corners", [
    [[0, 0], [40, 0], [40, 40]],
    [[0, 0], [float("nan"), 0], [40, 40], [0, 40]],
    [[0, 0], [40, 0], [40, 40], [-1, 40]],
    [[0, 0], [100, 0], [100, 40], [0, 40]],
    [[0, 0], [40, 40], [40, 0], [0, 40]],
    [[0, 0], [10, 0], [20, 0], [30, 0]],
])
def test_invalid_corners_cannot_create_a_measured_profile(corners):
    profile = new_profile()
    with pytest.raises(ValueError):
        measure_photograph(profile, np.ones((100, 100, 3)), corners, plate={})
    assert profile["status"] == "uncalibrated"
    assert all(patch["rgb"] is None for patch in profile["patches"])
