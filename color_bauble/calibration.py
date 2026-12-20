"""Calibration target, profile JSON, and manual four-corner measurement.

The target uses the same bottom-to-top stack as the medallion: white skin,
then C, M, Y, then rear white. Patch (0,0,0,0) is a clear hole so the
backlight can be sampled. No patch color in the shipped profile is a
measurement; `rgb` stays null until a photograph is imported.
"""

from __future__ import annotations

import json
from itertools import product

import numpy as np
from trimesh import Trimesh
from color_bauble.color_math import linear_to_srgb, srgb_to_linear
from color_bauble.meshes import occupancy_meshes


def calibration_recipes(max_level: int = 4) -> list[tuple[int, int, int, int]]:
    """Coarse factorial plus ramps. Keeps the plate near 100 patches."""

    recipes: set[tuple[int, int, int, int]] = {(0, 0, 0, 0)}
    coarse = [0, 2, max_level]
    for combo in product(coarse, repeat=4):
        if sum(combo) <= max_level * 2 + 2:
            recipes.add(tuple(int(v) for v in combo))
    for channel in range(4):
        for level in range(max_level + 1):
            layers = [0, 0, 0, 0]
            layers[channel] = level
            recipes.add(tuple(layers))
    for level in range(max_level + 1):
        recipes.add((level, level, level, 0))
        recipes.add((level, level, level, min(2, max_level)))
    return sorted(recipes)


def new_profile(
    *,
    profile_id: str = "bambu_cmyw_v1",
    nozzle_mm: float = 0.2,
    layer_height_mm: float = 0.10,
    printer: str = "Bambu Lab P1S",
    led: str = "White LED, type not recorded",
) -> dict:
    patches = []
    for c, m, y, w in calibration_recipes():
        patches.append(
            {
                "id": f"C{c}_M{m}_Y{y}_W{w}",
                "c": c,
                "m": m,
                "y": y,
                "w": w,
                "rgb": None,
            }
        )
    return {
        "schema": "color-bauble.calibration/v1",
        "profile_id": profile_id,
        "status": "uncalibrated",
        "label": None,
        "printer": printer,
        "ams": True,
        "nozzle_mm": nozzle_mm,
        "layer_height_mm": layer_height_mm,
        "led": led,
        "filaments": {
            "C": "unspecified cyan translucent PLA",
            "M": "unspecified magenta translucent PLA",
            "Y": "unspecified yellow translucent PLA",
            "W": "unspecified white PLA",
        },
        "stack_order_bottom_to_top": ["Wskin", "C", "M", "Y", "Wrear"],
        "note": "rgb is null until a backlit photograph is measured. Do not invent patch colors.",
        "patches": patches,
        "capture": {"white_balance": None, "warnings": []},
    }


def _split(c: int, m: int, y: int, w: int, skin: int, seat: int) -> tuple[int, int, int, int, int]:
    skin_count = min(skin, w)
    return skin_count, c, m, y, max(0, w - skin_count)


def build_calibration_plate(
    profile: dict,
    *,
    patch_mm: float = 8.0,
    gap_mm: float = 1.4,
    columns: int = 10,
) -> tuple[dict[str, Trimesh], dict]:
    recipes = [(p["c"], p["m"], p["y"], p["w"], p["id"]) for p in profile["patches"]]
    layer_h = float(profile["layer_height_mm"])
    seat = max(sum(item[:4]) for item in recipes) + 1
    rows = int(np.ceil(len(recipes) / columns))
    pitch = 0.40 if patch_mm >= 6 else layer_h
    cells = max(4, int(round(patch_mm / pitch)))
    gap_cells = max(1, int(round(gap_mm / pitch)))
    nx = columns * cells + (columns + 1) * gap_cells
    ny = rows * cells + (rows + 1) * gap_cells
    grids = {name: np.zeros((nx, ny, seat), dtype=bool) for name in ("C", "M", "Y", "W")}
    # Side rails keep every swatch in register when the target is lifted for backlighting.
    period = cells + gap_cells
    x_rails = np.arange(nx) % period < gap_cells
    y_rails = np.arange(ny) % period < gap_cells
    rails = x_rails[:, None] | y_rails[None, :]
    notch_width = max(1, cells // 3)
    notch_start = gap_cells + (cells - notch_width) // 2
    rails[notch_start : notch_start + notch_width, :gap_cells] = False
    frame_layers = max(1, seat - 1)
    grids["W"][:, :, :frame_layers] = rails[:, :, None]
    layout = []
    for index, (c, m, y, w, patch_id) in enumerate(recipes):
        col = index % columns
        row = index // columns
        x0 = gap_cells + col * (cells + gap_cells)
        y0 = gap_cells + row * (cells + gap_cells)
        skin, cc, mm, yy, rear = _split(c, m, y, w, 1 if w else 0, seat)
        # A zero recipe stays empty: it is the backlight hole.
        z = 0
        for name, count in (("W", skin), ("C", cc), ("M", mm), ("Y", yy), ("W", rear)):
            if count <= 0:
                continue
            grids[name][x0 : x0 + cells, y0 : y0 + cells, z : z + count] = True
            z += count
        layout.append(
            {
                "id": patch_id,
                "row": row,
                "column": col,
                "center_mm": [
                    (x0 + cells / 2.0) * pitch,
                    (y0 + cells / 2.0) * pitch,
                ],
                "clear": c == m == y == w == 0,
            }
        )
    meshes = occupancy_meshes(grids, pitch_xy=pitch, pitch_z=layer_h, origin=(0.0, 0.0, 0.0))
    meta = {
        "pitch_mm": pitch,
        "patch_mm": patch_mm,
        "columns": columns,
        "rows": rows,
        "width_mm": nx * pitch,
        "height_mm": ny * pitch,
        "click_order": "top-left, top-right, bottom-right, bottom-left of the patch field",
        "frame": {
            "material": "W",
            "height_mm": frame_layers * layer_h,
            "orientation": "Face the bed-contact side. Place the notched edge at the top with the notch over the first column.",
        },
        "corners_mm": [
            [gap_cells * pitch, gap_cells * pitch],
            [(gap_cells + columns * cells + (columns - 1) * gap_cells) * pitch, gap_cells * pitch],
            [
                (gap_cells + columns * cells + (columns - 1) * gap_cells) * pitch,
                (gap_cells + rows * cells + (rows - 1) * gap_cells) * pitch,
            ],
            [gap_cells * pitch, (gap_cells + rows * cells + (rows - 1) * gap_cells) * pitch],
        ],
        "patches": layout,
        "seat_layers": seat,
        "layer_height_mm": layer_h,
    }
    return meshes, meta


def save_profile(profile: dict) -> str:
    return json.dumps(profile, indent=2)


def load_profile(text: str) -> dict:
    profile = json.loads(text)
    if profile.get("schema") != "color-bauble.calibration/v1":
        raise ValueError("Unsupported calibration schema.")
    return profile


def _homography(source: np.ndarray, destination: np.ndarray) -> np.ndarray:
    matrix = []
    for (x, y), (u, v) in zip(source, destination, strict=True):
        matrix.append([-x, -y, -1, 0, 0, 0, x * u, y * u, u])
        matrix.append([0, 0, 0, -x, -y, -1, x * v, y * v, v])
    _u, _s, vh = np.linalg.svd(np.asarray(matrix, dtype=np.float64))
    homography = vh[-1].reshape(3, 3)
    return homography / homography[2, 2]


def _apply(homography: np.ndarray, points: np.ndarray) -> np.ndarray:
    homogeneous = np.concatenate([points, np.ones((len(points), 1))], axis=1)
    mapped = homogeneous @ homography.T
    return mapped[:, :2] / mapped[:, 2:3]


def measure_photograph(
    profile: dict,
    image_rgb: np.ndarray,
    corners_px: list[list[float]],
    *,
    plate: dict,
) -> dict:
    """Sample each patch after a four-point perspective map.

    `corners_px` are the plate field corners in the photograph, in the order
    top-left, top-right, bottom-right, bottom-left. White balance divides by
    the clear-hole sample when that sample is not clipped.
    """

    if not isinstance(corners_px, list) or len(corners_px) != 4:
        raise ValueError("Click the four field corners.")
    image = np.asarray(image_rgb, dtype=np.float64)
    destination = np.asarray(corners_px, dtype=np.float64)
    if destination.shape != (4, 2) or not np.isfinite(destination).all():
        raise ValueError("Use four finite X/Y pixel coordinates.")
    height, width = image.shape[:2]
    if (destination < 0).any() or (destination[:, 0] >= width).any() or (destination[:, 1] >= height).any():
        raise ValueError("All four corners must lie inside the photograph.")
    edges = np.roll(destination, -1, axis=0) - destination
    following = np.roll(edges, -1, axis=0)
    turns = edges[:, 0] * following[:, 1] - edges[:, 1] * following[:, 0]
    if not (turns > 1e-6).all():
        raise ValueError("Select a nonempty field clockwise: top left, top right, bottom right, bottom left.")
    if image.max() > 1.5:
        image = image / 255.0
    source = np.asarray(plate["corners_mm"], dtype=np.float64)
    homography = _homography(source, destination)
    centers = np.asarray([patch["center_mm"] for patch in plate["patches"]], dtype=np.float64)
    mapped = _apply(homography, centers)
    height, width = image.shape[:2]
    radius = max(2, int(round(min(height, width) * 0.008)))
    measured: dict[str, np.ndarray] = {}
    warnings: list[str] = []
    for patch, (x, y) in zip(plate["patches"], mapped, strict=True):
        x0 = int(np.clip(round(x) - radius, 0, width - 1))
        x1 = int(np.clip(round(x) + radius + 1, 1, width))
        y0 = int(np.clip(round(y) - radius, 0, height - 1))
        y1 = int(np.clip(round(y) + radius + 1, 1, height))
        window = image[y0:y1, x0:x1]
        if window.size == 0:
            warnings.append(f"{patch['id']} fell outside the photograph.")
            continue
        measured[patch["id"]] = np.median(window.reshape(-1, 3), axis=0)
    updated = json.loads(json.dumps(profile))
    clear = measured.get("C0_M0_Y0_W0")
    balance = None
    if clear is not None:
        linear_clear = srgb_to_linear(clear)
        if float(np.max(clear)) > 0.98:
            warnings.append("The clear patch is clipped. White balance was not applied.")
        elif float(np.min(linear_clear)) < 1e-4:
            warnings.append("The clear patch is too dark to use as a backlight reference.")
        else:
            balance = linear_clear
    for patch in updated["patches"]:
        sample = measured.get(patch["id"])
        if sample is None:
            continue
        linear = srgb_to_linear(sample)
        if balance is not None and not patch["id"].endswith("C0_M0_Y0_W0") and patch["id"] != "C0_M0_Y0_W0":
            linear = np.clip(linear / balance, 0.0, 1.0)
        rgb = linear_to_srgb(linear)
        patch["rgb"] = [round(float(channel), 5) for channel in rgb]
    updated["status"] = "measured" if len(measured) >= 8 else "uncalibrated"
    updated["capture"] = {
        "white_balance": None if balance is None else [round(float(v), 5) for v in balance],
        "warnings": warnings,
        "corners_px": corners_px,
    }
    if updated["status"] == "measured":
        updated["label"] = (
            f"{updated['printer']}, {updated['nozzle_mm']} mm nozzle, "
            f"{updated['layer_height_mm']} mm layers, {updated['led']}"
        )
    return updated


def profile_patch_count(profile: dict) -> int:
    return len(profile["patches"])


def synthetic_backlit_photo(plate: dict, fill_rgb: tuple[int, int, int] = (210, 210, 210)) -> np.ndarray:
    """Test helper: a flat image with a unique color at each patch center.

    This is not a photograph of filament. Tests use it to prove the sampler
    writes the encoded color onto the matching patch id.
    """

    width = int(plate["width_mm"] * 4)
    height = int(plate["height_mm"] * 4)
    image = np.zeros((height, width, 3), dtype=np.uint8)
    image[:] = fill_rgb
    for index, patch in enumerate(plate["patches"]):
        cx, cy = patch["center_mm"]
        px, py = int(cx * 4), int(cy * 4)
        color = (
            20 + (index * 37) % 200,
            30 + (index * 17) % 180,
            40 + (index * 53) % 160,
        )
        if patch.get("clear"):
            color = (255, 255, 255)
        image[py - 3 : py + 4, px - 3 : px + 4] = color
        patch["_test_rgb"] = color
    return image
