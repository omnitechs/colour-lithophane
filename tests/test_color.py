import numpy as np
import pytest

from color_bauble.color_math import (
    AnalyticalColorModel,
    LutColorModel,
    MeasuredPatch,
    adjust_srgb,
    oklab_to_srgb,
    srgb_to_oklab,
)


def test_oklab_roundtrip_primary():
    original = np.array([0.2, 0.4, 0.8])
    recovered = oklab_to_srgb(srgb_to_oklab(original))
    assert np.allclose(recovered, original, atol=1e-4)


def test_adjustments_are_identity_at_defaults():
    image = np.array([[[0.2, 0.4, 0.6], [0.0, 0.0, 0.0], [1.0, 0.5, 0.25]]])
    assert np.allclose(adjust_srgb(image), image, atol=1e-6)


def test_red_uses_magenta_and_yellow_more_than_cyan():
    model = AnalyticalColorModel()
    target = np.array([0.85, 0.05, 0.05])
    layers, error = model.find_best(
        target,
        layer_height_mm=0.1,
        min_layers=4,
        max_layers=12,
        mode="balanced",
        skin_layers=1,
    )
    cyan, magenta, yellow, _white = (int(v) for v in layers)
    assert magenta > cyan
    assert yellow > cyan
    assert error < 0.35


def test_green_and_blue_follow_the_subtractive_axes():
    model = AnalyticalColorModel()
    kwargs = dict(layer_height_mm=0.1, min_layers=4, max_layers=12, mode="balanced", skin_layers=1)
    green, _ = model.find_best(np.array([0.05, 0.75, 0.08]), **kwargs)
    blue, _ = model.find_best(np.array([0.05, 0.08, 0.8]), **kwargs)
    assert int(green[0]) > int(green[1])  # more cyan than magenta
    assert int(green[2]) > int(green[1])  # more yellow than magenta
    assert int(blue[0]) > int(blue[2])
    assert int(blue[1]) > int(blue[2])


def test_white_is_thinner_than_black():
    model = AnalyticalColorModel()
    kwargs = dict(layer_height_mm=0.1, min_layers=2, max_layers=12, mode="balanced", skin_layers=1)
    white, _ = model.find_best(np.array([0.95, 0.95, 0.95]), **kwargs)
    black, _ = model.find_best(np.array([0.02, 0.02, 0.02]), **kwargs)
    assert int(white.sum()) < int(black.sum())


def test_best_mode_is_at_least_as_close_as_fast_mode():
    model = AnalyticalColorModel()
    target = np.array([[0.9, 0.2, 0.15], [0.2, 0.3, 0.8]])
    kwargs = dict(layer_height_mm=0.1, min_layers=4, max_layers=10, skin_layers=1)
    _fast, fast_error = model.find_best(target, mode="fast", **kwargs)
    _best, best_error = model.find_best(target, mode="best", **kwargs)
    assert np.all(best_error <= fast_error + 1e-8)


def test_lut_fast_returns_a_measured_recipe_for_each_pixel():
    patches = []
    for c, m, y, w, rgb in (
        (0, 0, 0, 1, (0.9, 0.9, 0.9)),
        (4, 0, 0, 1, (0.2, 0.7, 0.75)),
        (0, 4, 0, 1, (0.75, 0.2, 0.55)),
        (0, 0, 4, 1, (0.8, 0.75, 0.2)),
        (2, 2, 0, 1, (0.45, 0.25, 0.5)),
        (0, 2, 2, 1, (0.7, 0.35, 0.25)),
        (2, 0, 2, 1, (0.3, 0.55, 0.25)),
        (1, 1, 1, 2, (0.4, 0.4, 0.35)),
    ):
        patches.append(MeasuredPatch((c, m, y, w), rgb))
    model = LutColorModel(patches, "test filaments")
    layers, error = model.find_best(
        np.array([[(0.75, 0.2, 0.55), (0.2, 0.7, 0.75)]]),
        layer_height_mm=0.1,
        min_layers=1,
        max_layers=12,
        mode="fast",
        skin_layers=1,
    )
    np.testing.assert_array_equal(layers, [[(0, 4, 0, 1), (4, 0, 0, 1)]])
    assert np.all(error < 0.02)
    assert model.calibrated is True


@pytest.mark.parametrize("mode", ["fast", "balanced", "best"])
def test_lut_respects_shell_limits_when_every_measured_recipe_is_too_thin(mode):
    patches = [MeasuredPatch((cyan, 0, 0, 0), (0.9 - cyan / 10, 0.8, 0.8)) for cyan in range(8)]
    model = LutColorModel(patches, "thin test patches")
    target = np.array([[0.9, 0.8, 0.8], [0.2, 0.8, 0.8]])
    layers, _ = model.find_best(
        target,
        layer_height_mm=0.1,
        min_layers=12,
        max_layers=12,
        mode=mode,
        skin_layers=2,
    )
    assert np.all(layers >= 0)
    assert np.all(layers[:, 3] >= 2)
    np.testing.assert_array_equal(layers.sum(axis=1), [12, 12])


def test_lut_fast_avoids_measured_patches_without_a_skin():
    patches = [MeasuredPatch((cyan, 0, 0, 0), (0.9 - cyan / 10, 0.8, 0.8)) for cyan in range(7)]
    patches.append(MeasuredPatch((2, 1, 2, 1), (0.6, 0.7, 0.4)))
    model = LutColorModel(patches, "mixed test patches")
    layers, _ = model.find_best(
        np.array([0.9, 0.8, 0.8]),
        layer_height_mm=0.1,
        min_layers=4,
        max_layers=8,
        mode="fast",
        skin_layers=1,
    )
    np.testing.assert_array_equal(layers, [2, 1, 2, 1])


@pytest.mark.parametrize(("min_layers", "max_layers", "skin_layers"), [(12, 8, 1), (4, 8, 9)])
def test_lut_rejects_unsatisfiable_shell_limits(min_layers, max_layers, skin_layers):
    patches = [MeasuredPatch((cyan, 0, 0, 1), (0.9 - cyan / 10, 0.8, 0.8)) for cyan in range(8)]
    model = LutColorModel(patches, "test filaments")
    with pytest.raises(ValueError, match="No printable CMYW combination"):
        model.find_best(
            np.array([0.6, 0.7, 0.8]),
            layer_height_mm=0.1,
            min_layers=min_layers,
            max_layers=max_layers,
            mode="fast",
            skin_layers=skin_layers,
        )
