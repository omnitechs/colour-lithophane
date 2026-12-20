"""Build a two-hemisphere photo lithophane, in color.

The photograph is the curved wall of the ball, the same kind of object as a
white 3D-printed photo ornament. Cyan, magenta, yellow, and white sit in
radial layers inside that wall. A light in the center shines through the
curve. The outside of the front hemisphere is a smooth sphere.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont

from color_bauble.color_math import (
    AnalyticalColorModel,
    ColorModel,
    LutColorModel,
    MeasuredPatch,
    adjust_srgb,
    delta_e_oklab,
    split_white_layers,
    srgb_to_oklab,
)
from color_bauble.mapping import direction_to_uv, sample_image
from color_bauble.hardware import HardwareProfile, layer_height_for_nozzle, min_xy_feature_mm

from color_bauble.caps import DEFAULT_CAP, opening_theta, require_cap
from color_bauble.meshes import hemisphere_channel_mesh, hemisphere_mesh, lock_ring_mesh, voxel_mesh


@dataclass
class OrnamentRequest:
    diameter_mm: float = 90.0
    nozzle_mm: float = 0.2
    layer_height_mm: float | None = None
    clearance_mm: float = 0.25
    min_shell_mm: float = 0.8
    max_shell_mm: float = 1.6
    match_mode: str = "balanced"
    projection: str = "wrap"
    zoom: float = 1.0
    pan_x: float = 0.0
    pan_y: float = 0.0
    rotation_deg: float = 0.0
    exposure: float = 0.0
    contrast: float = 0.0
    saturation: float = 0.0
    gamma: float = 1.0
    shadow: float = 0.0
    highlight: float = 0.0
    skin_layers: int = 1
    rim_mm: float = 1.6
    grid_n: int | None = None
    text: str = ""
    cap: str = DEFAULT_CAP
    hardware: HardwareProfile = field(default_factory=HardwareProfile)


@dataclass
class Part:
    name: str
    role: str
    material: str
    assembly: trimesh.Trimesh
    print_pose: trimesh.Trimesh
    print_group: str


@dataclass
class OrnamentResult:
    parts: list[Part]
    preview_srgb: np.ndarray
    error: np.ndarray
    gamut_mask: np.ndarray
    estimate: dict
    calibration_label: str
    calibrated: bool
    notes: list[str]


def _layers_from_mm(value_mm: float, layer_height: float, at_least: int) -> int:
    return max(at_least, int(round(value_mm / layer_height)))


def _circle_masks(n: int, radius: float, rim_mm: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float]:
    edges = np.linspace(-radius, radius, n + 1)
    centers = (edges[:-1] + edges[1:]) / 2.0
    pitch = float(edges[1] - edges[0])
    xx, yy = np.meshgrid(centers, centers, indexing="ij")
    rho = np.hypot(xx, yy)
    disc = rho <= radius - pitch * 0.15
    image = rho <= max(radius - rim_mm, pitch * 2)
    rim = disc & ~image
    return xx, yy, disc, image, rim, pitch


def _render_text_mask(text: str, width: int, height: int) -> np.ndarray:
    canvas = Image.new("L", (width, height), 0)
    if text.strip():
        draw = ImageDraw.Draw(canvas)
        font = ImageFont.load_default()
        draw.text((1, 1), text.strip()[:42], fill=255, font=font)
    mask = np.asarray(canvas, dtype=np.uint8) > 0
    return mask.T  # x, y


def nameplate_mesh(text: str, *, pitch: float = 0.45) -> trimesh.Trimesh:
    width_mm, height_mm, thick_mm = 64.0, 16.0, 2.4
    nx = int(round(width_mm / pitch))
    ny = int(round(height_mm / pitch))
    nz = max(3, int(round(thick_mm / pitch)))
    occupied = np.ones((nx, ny, nz), dtype=bool)
    hole_r = 3.0
    cx, cy = 8.0, height_mm / 2.0
    xs = (np.arange(nx) + 0.5) * pitch
    ys = (np.arange(ny) + 0.5) * pitch
    xx, yy = np.meshgrid(xs, ys, indexing="ij")
    occupied[np.hypot(xx - cx, yy - cy) <= hole_r] = False
    mask = _render_text_mask(text, nx - 18, ny - 2)
    x0 = 16
    y0 = max(0, (ny - mask.shape[1]) // 2)
    x1 = min(nx, x0 + mask.shape[0])
    y1 = min(ny, y0 + mask.shape[1])
    if text.strip():
        occupied[x0:x1, y0:y1, -1] &= ~mask[: x1 - x0, : y1 - y0]
    return voxel_mesh(occupied, pitch, pitch, origin=(0.0, 0.0, 0.0))


def _model_from_profile(profile: dict | None) -> ColorModel:
    if not profile or profile.get("status") != "measured":
        return AnalyticalColorModel()
    patches = []
    for patch in profile.get("patches", []):
        rgb = patch.get("rgb")
        if rgb is None:
            continue
        patches.append(
            MeasuredPatch(
                layers=(int(patch["c"]), int(patch["m"]), int(patch["y"]), int(patch["w"])),
                rgb=(float(rgb[0]) / 255.0, float(rgb[1]) / 255.0, float(rgb[2]) / 255.0)
                if max(rgb) > 1.5
                else (float(rgb[0]), float(rgb[1]), float(rgb[2])),
            )
        )
    if len(patches) < 8:
        return AnalyticalColorModel()
    note = profile.get("label") or profile.get("profile_id") or "measured profile"
    return LutColorModel(patches, note)


def _solve_medallion(
    image_srgb: np.ndarray,
    *,
    request: OrnamentRequest,
    model: ColorModel,
    z_rel: float,
    radius: float,
    xx: np.ndarray,
    yy: np.ndarray,
    image_mask: np.ndarray,
    layer_height: float,
    min_layers: int,
    max_layers: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    directions = medallion_directions(xx, yy, z_rel)
    sampled = sample_image(
        image_srgb,
        directions,
        projection=request.projection,
        zoom=request.zoom,
        pan_x=request.pan_x,
        pan_y=request.pan_y,
        rotation_deg=request.rotation_deg,
        fill=(1.0, 1.0, 1.0),
    )
    adjusted = adjust_srgb(
        sampled,
        exposure=request.exposure,
        contrast=request.contrast,
        saturation=request.saturation,
        gamma=request.gamma,
        shadow=request.shadow,
        highlight=request.highlight,
    )
    target = adjusted.copy()
    target[~image_mask] = 1.0
    layers, error = model.find_best(
        target,
        layer_height_mm=layer_height,
        min_layers=min_layers,
        max_layers=max_layers,
        mode=request.match_mode,
        skin_layers=request.skin_layers,
    )
    layers = layers.astype(np.int16)
    layers[~image_mask] = 0
    predicted = model.predict_srgb(layers, layer_height)
    predicted[~image_mask] = 1.0
    return layers, predicted, error, adjusted


def _filament_changes(grids: dict[str, np.ndarray]) -> int:
    """Count AMS switches for bottom-up layers, excluding the initial load."""

    present = {name: grid.any(axis=(0, 1)) for name, grid in grids.items()}
    height = next(iter(grids.values())).shape[2]
    changes = 0
    current = None
    for iz in range(height):
        for name in ("W", "C", "M", "Y"):
            column = present.get(name)
            if column is not None and iz < len(column) and column[iz]:
                if current is not None and current != name:
                    changes += 1
                current = name
    return changes


def _usage(grids: dict[str, np.ndarray], pitch_xy: float, pitch_z: float, hardware: HardwareProfile) -> dict:
    area = pitch_xy * pitch_xy
    volumes = {name: float(grid.sum()) * area * pitch_z for name, grid in grids.items()}
    filament_area = np.pi * (hardware.filament_diameter_mm / 2.0) ** 2
    lengths = {name: (volume / filament_area) if volume else 0.0 for name, volume in volumes.items()}
    grams = {name: volume / 1000.0 * hardware.filament_density_g_cm3 for name, volume in volumes.items()}
    return {"volume_mm3": volumes, "filament_mm": lengths, "grams": grams}


def _as_float_rgb(image: np.ndarray) -> np.ndarray:
    array = np.asarray(image, dtype=np.float64)
    if array.max() > 1.5:
        array = array / 255.0
    return np.clip(array, 0.0, 1.0)


def _resize_rgb(image: np.ndarray, max_side: int) -> np.ndarray:
    height, width = image.shape[:2]
    scale = max_side / max(height, width)
    if scale >= 0.999:
        return image
    resized = Image.fromarray(np.clip(image * 255.0, 0, 255).astype(np.uint8), "RGB")
    resized = resized.resize((max(1, int(width * scale)), max(1, int(height * scale))), Image.Resampling.LANCZOS)
    return np.asarray(resized, dtype=np.float64) / 255.0


def _solve_photo(
    image: np.ndarray,
    *,
    request: OrnamentRequest,
    model: ColorModel,
    layer_height: float,
    min_layers: int,
    max_layers: int,
    skin_layers: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    resized = _resize_rgb(image, 128 if request.grid_n is None else max(24, request.grid_n * 2))
    adjusted = adjust_srgb(
        resized,
        exposure=request.exposure,
        contrast=request.contrast,
        saturation=request.saturation,
        gamma=request.gamma,
        shadow=request.shadow,
        highlight=request.highlight,
    )
    layers, error = model.find_best(
        adjusted,
        layer_height_mm=layer_height,
        min_layers=min_layers,
        max_layers=max_layers,
        mode=request.match_mode,
        skin_layers=skin_layers,
    )
    predicted = model.predict_srgb(layers, layer_height)
    mask = np.ones(error.shape, dtype=bool)
    return layers.astype(np.int16), np.clip(predicted, 0, 1), error, mask


def _shell_fields(
    layers: np.ndarray,
    *,
    request: OrnamentRequest,
    radius: float,
    n_theta: int,
    n_phi: int,
    layer_height: float,
    min_layers: int,
    skin_layers: int,
    hemisphere: str,
    theta_min: float,
) -> dict:
    """Sample one photo onto a hemisphere.

    The logical angle phi runs around the hanging axis. The top half keeps
    that angle. The bottom half mirrors it so the seam meets the top half
    after the bottom is turned over.
    """

    theta = np.linspace(theta_min, np.pi / 2.0, n_theta)
    phi = np.linspace(0.0, 2.0 * np.pi, n_phi, endpoint=False)
    th, ph = np.meshgrid(theta, phi, indexing="ij")
    sin_th = np.sin(th)
    local_x = sin_th * np.cos(ph)
    local_y = sin_th * np.sin(ph)
    local_z = np.cos(th)
    if hemisphere == "bottom":
        local_y = -local_y
    if hemisphere == "top":
        world = np.stack((local_x, local_z, -local_y), axis=-1)
    else:
        world = np.stack((local_x, -local_z, local_y), axis=-1)
    directions = world
    u, v, covered = direction_to_uv(
        directions,
        projection=request.projection,
        zoom=request.zoom,
        pan_x=request.pan_x,
        pan_y=request.pan_y,
        rotation_deg=request.rotation_deg,
    )
    height, width = layers.shape[:2]
    ui = np.clip(np.rint(u * (width - 1)).astype(np.int32), 0, width - 1)
    vi = np.clip(np.rint(v * (height - 1)).astype(np.int32), 0, height - 1)
    inside = covered & (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1)
    sampled = np.zeros(th.shape + (4,), dtype=np.int16)
    sampled[inside] = layers[vi[inside], ui[inside]]
    sampled[~inside, 3] = min_layers
    if np.any(sampled[..., 3] < skin_layers):
        raise ValueError("A shell cell lacks the required white exterior layers.")
    skin, cyan, magenta, yellow, rear = split_white_layers(sampled, skin_layers)
    has_color = (cyan + magenta + yellow) > 0
    outer_white = np.where(has_color, skin, skin + rear) * layer_height
    rear_white = np.where(has_color, rear, 0) * layer_height
    return {
        "theta_max": np.pi / 2.0,
        "theta_min": theta_min,
        "hemisphere": hemisphere,
        "outer_white": outer_white,
        "rear_white": rear_white,
        "C": cyan * layer_height,
        "M": magenta * layer_height,
        "Y": yellow * layer_height,
        "radius": radius,
        "inside": inside,
    }


def _concat_meshes(meshes: list[trimesh.Trimesh]) -> trimesh.Trimesh:
    vertices = []
    faces = []
    offset = 0
    for mesh in meshes:
        vertices.append(np.asarray(mesh.vertices))
        faces.append(np.asarray(mesh.faces) + offset)
        offset += len(mesh.vertices)
    combined = trimesh.Trimesh(vertices=np.vstack(vertices), faces=np.vstack(faces), process=False)
    if combined.volume < 0:
        combined.invert()
    return combined


def _band_mesh(thickness: np.ndarray, *, radius: float, center_z: float, theta_max: float, flange_width: float, flange_drop: float) -> trimesh.Trimesh | None:
    if float(np.max(thickness)) <= 0.04:
        return None
    outer = np.full(thickness.shape, radius, dtype=np.float64)
    # Thickness is measured inward from `radius` only for the outermost band.
    # Callers pass thickness already positioned by shrinking `radius`.
    inner = outer - thickness
    return hemisphere_channel_mesh(
        inner,
        outer,
        theta_max=theta_max,
        center_z=center_z,
        flange_width=flange_width,
        flange_drop=flange_drop,
    )


def _channel_meshes(
    fields: dict,
    *,
    radius: float,
    center_z: float,
    flange_width: float,
    flange_drop: float,
    layer_height: float,
    cap: bool = False,
    cap_id: str | None = None,
) -> dict[str, trimesh.Trimesh]:
    del layer_height
    theta_max = float(fields["theta_max"])
    theta_min = float(fields["theta_min"])
    cursor = np.full(fields["outer_white"].shape, radius, dtype=np.float64)
    meshes: dict[str, list[trimesh.Trimesh]] = {"C": [], "M": [], "Y": [], "W": []}

    def take(name: str, thickness: np.ndarray, flange: bool, with_cap: bool) -> None:
        outer = cursor.copy()
        inner = np.maximum(cursor - thickness, radius * 0.2)
        if float(np.max(outer - inner)) > 0.04:
            meshes[name].append(
                hemisphere_channel_mesh(
                    inner,
                    outer,
                    theta_max=theta_max,
                    theta_min=theta_min,
                    center_z=center_z,
                    flange_width=flange_width if flange else 0.0,
                    flange_drop=flange_drop if flange else 0.0,
                    cap=with_cap,
                    cap_id=cap_id if with_cap else None,
                )
            )
        cursor[:] = inner

    take("W", fields["outer_white"], True, cap)
    take("C", fields["C"], False, False)
    take("M", fields["M"], False, False)
    take("Y", fields["Y"], False, False)
    take("W", fields["rear_white"], False, False)
    built = {}
    for name, parts in meshes.items():
        if not parts:
            continue
        mesh = parts[0] if len(parts) == 1 else _concat_meshes(parts)
        if fields.get("hemisphere") == "bottom":
            mesh.vertices[:, 1] *= -1
            if mesh.volume < 0:
                mesh.invert()
        built[name] = mesh
    return built


def _shell_filament_changes(fields: dict, *, center_z: float, radius: float, layer_height: float) -> int:
    theta = np.linspace(0.0, np.pi / 2.0, fields["outer_white"].shape[0])
    bands = (
        ("W", fields["outer_white"]),
        ("C", fields["C"]),
        ("M", fields["M"]),
        ("Y", fields["Y"]),
        ("W", fields["rear_white"]),
    )
    cursor = np.full(fields["outer_white"].shape, radius, dtype=np.float64)
    intervals = []
    for name, thickness in bands:
        outer = cursor.copy()
        inner = cursor - thickness
        z_hi = center_z + outer * np.cos(theta)[:, None]
        z_lo = center_z + inner * np.cos(theta)[:, None]
        intervals.append((name, np.minimum(z_lo, z_hi), np.maximum(z_lo, z_hi)))
        cursor = inner
    z_values = np.arange(0.0, center_z + radius + layer_height, layer_height)
    changes = 0
    current = None
    for z in z_values:
        present = []
        for name, z_lo, z_hi in intervals:
            if np.any((z_lo <= z) & (z <= z_hi) & ((z_hi - z_lo) > 1e-6)):
                if name not in present:
                    present.append(name)
        for name in present:
            if current is not None and current != name:
                changes += 1
            current = name
    return changes


def _shell_usage(fields: dict, layer_height: float, hardware: HardwareProfile) -> dict:
    del layer_height
    theta = np.linspace(0.0, np.pi / 2.0, fields["outer_white"].shape[0])
    phi_count = fields["outer_white"].shape[1]
    dtheta = (theta[1] - theta[0]) if len(theta) > 1 else 1.0
    dphi = 2.0 * np.pi / phi_count
    # Cell area on the sphere, evaluated at the top of each cell.
    ring = np.maximum(np.sin(theta), 0.05) * fields["radius"] * dphi * fields["radius"] * dtheta
    area = np.repeat(ring[:, None], phi_count, axis=1)

    def volume(thickness: np.ndarray) -> float:
        return float(np.sum(thickness * area))

    volumes = {
        "C": volume(fields["C"]),
        "M": volume(fields["M"]),
        "Y": volume(fields["Y"]),
        "W": volume(fields["outer_white"] + fields["rear_white"]),
    }
    filament_area = np.pi * (hardware.filament_diameter_mm / 2.0) ** 2
    return {
        "volume_mm3": volumes,
        "filament_mm": {name: (value / filament_area) if value else 0.0 for name, value in volumes.items()},
        "grams": {name: value / 1000.0 * hardware.filament_density_g_cm3 for name, value in volumes.items()},
    }


def build_ornament(
    front_srgb: np.ndarray,
    request: OrnamentRequest,
    *,
    back_srgb: np.ndarray | None = None,
    calibration: dict | None = None,
) -> OrnamentResult:
    if request.diameter_mm < 50 or request.diameter_mm > 160:
        raise ValueError("Diameter must stay between 50 and 160 mm.")
    if not 0.15 <= request.clearance_mm <= 0.5:
        raise ValueError("Assembly clearance must be between 0.15 and 0.5 mm.")
    if request.match_mode not in {"fast", "balanced", "best"}:
        raise ValueError("Match mode must be fast, balanced, or best.")
    layer_height = float(request.layer_height_mm or layer_height_for_nozzle(request.nozzle_mm))
    if abs(request.hardware.first_layer_height_mm - layer_height) > 1e-6:
        # The caller can still override. The note is attached below.
        pass
    skin_layers = max(1, request.skin_layers)
    min_layers = _layers_from_mm(request.min_shell_mm, layer_height, skin_layers)
    max_layers = _layers_from_mm(request.max_shell_mm, layer_height, min_layers)
    if max_layers < min_layers:
        raise ValueError("Maximum shell thickness is below the minimum.")
    radius = request.diameter_mm / 2.0
    wall = min(2.4, max(1.6, request.diameter_mm * 0.026))
    flange_width = 2.4
    flange_height = 2.0
    feature = min_xy_feature_mm(request.nozzle_mm)
    grid_n = request.grid_n or int(np.clip(round(np.pi * radius / max(feature * 3.0, 1.2)), 28, 64))
    model = _model_from_profile(calibration)
    notes = [
        "One photograph wraps the whole ball, top and bottom.",
        "The hanging cap is part of the top half.",
        "A P1S with one nozzle will change filament many times because several colors share each layer of the dome.",
        "Set the slicer layer height and the first layer height to "
        f"{layer_height:.2f} mm. A thicker first layer shifts the color stack.",
        "Assign filaments by part name: C cyan, M magenta, Y yellow, W white.",
        "Print each hemisphere dome-up, flange on the bed. Put the LED in before the halves snap together.",
    ]
    if not model.calibrated:
        notes.append("Preview and solver are SIMULATED / UNCALIBRATED. Do not treat colors as measured PLA transmission.")
    else:
        notes.append(f"CALIBRATED FOR: {model.profile_note}.")  # type: ignore[attr-defined]
    if abs(request.hardware.first_layer_height_mm - layer_height) > 1e-6:
        notes.append("Hardware profile first-layer height differs from the color layer height.")

    front = _as_float_rgb(front_srgb)
    solved, predicted, error, image_mask = _solve_photo(
        front,
        request=request,
        model=model,
        layer_height=layer_height,
        min_layers=min_layers,
        max_layers=max_layers,
        skin_layers=skin_layers,
    )
    n_phi = max(12, grid_n)
    n_theta = max(8, grid_n // 2)
    cap_profile = require_cap(request.cap)
    theta_cap = opening_theta(radius, cap_profile)
    notes.append(cap_profile.detail)
    if cap_profile.lamp_length_mm and cap_profile.lamp_length_mm > request.diameter_mm - 16:
        notes.append(
            f"The published lamp is {cap_profile.lamp_length_mm:.0f} mm long, so it fills most of a {request.diameter_mm:.0f} mm ball."
        )
    notes.append("Use an LED tree light in the cap. A hot incandescent bulb can soften the PLA.")
    shell_kwargs = dict(
        request=request,
        radius=radius,
        n_theta=n_theta,
        n_phi=n_phi,
        layer_height=layer_height,
        min_layers=min_layers,
        skin_layers=skin_layers,
    )
    top_fields = _shell_fields(solved, hemisphere="top", theta_min=theta_cap, **shell_kwargs)
    bottom_fields = _shell_fields(solved, hemisphere="bottom", theta_min=0.0, **shell_kwargs)
    mesh_kwargs = dict(
        radius=radius,
        center_z=0.0,
        flange_width=flange_width,
        flange_drop=flange_height,
        layer_height=layer_height,
    )
    top_meshes = _channel_meshes(top_fields, cap=True, cap_id=cap_profile.id, **mesh_kwargs)
    bottom_meshes = _channel_meshes(bottom_fields, cap=False, **mesh_kwargs)
    ring_local = lock_ring_mesh(
        flange_outer_radius=radius + flange_width,
        flange_height=flange_height,
        clearance=request.clearance_mm,
        n_phi=72,
    )
    def translated(mesh: trimesh.Trimesh, matrix: np.ndarray) -> trimesh.Trimesh:
        copied = mesh.copy()
        copied.apply_transform(matrix)
        return copied

    def translation(x: float, y: float, z: float) -> np.ndarray:
        matrix = np.eye(4)
        matrix[:3, 3] = (x, y, z)
        return matrix

    def rotation_x(degrees: float) -> np.ndarray:
        radians = np.deg2rad(degrees)
        matrix = np.eye(4)
        cosine, sine = np.cos(radians), np.sin(radians)
        matrix[1, 1] = cosine
        matrix[1, 2] = -sine
        matrix[2, 1] = sine
        matrix[2, 2] = cosine
        return matrix

    top_assembly = rotation_x(-90)
    bottom_assembly = rotation_x(90)
    ring_assembly = rotation_x(-90)

    parts: list[Part] = []
    for group, meshes, assembly_transform in (
        ("top", top_meshes, top_assembly),
        ("bottom", bottom_meshes, bottom_assembly),
    ):
        # The shell is one physical object. A channel with no bed contact must
        # start at its original height relative to the other channels.
        bed_z = min(float(mesh.bounds[0, 2]) for mesh in meshes.values())
        print_transform = translation(0, 0, -bed_z)
        for channel, mesh in meshes.items():
            parts.append(Part(
                f"{group}-{channel}", "shell", channel,
                translated(mesh, assembly_transform), translated(mesh, print_transform), group,
            ))
    parts.append(Part(
        "lock-ring", "lock", "W", translated(ring_local, ring_assembly), _lift_to_bed(ring_local),
        "lock-ring",
    ))

    changes = _shell_filament_changes(top_fields, center_z=0.0, radius=radius, layer_height=layer_height)
    changes += _shell_filament_changes(bottom_fields, center_z=0.0, radius=radius, layer_height=layer_height)
    usage = _shell_usage(top_fields, layer_height, request.hardware)
    bottom_usage = _shell_usage(bottom_fields, layer_height, request.hardware)
    for bucket in ("volume_mm3", "filament_mm", "grams"):
        for name, value in bottom_usage[bucket].items():
            usage[bucket][name] = usage[bucket].get(name, 0.0) + value
    threshold = 0.08
    gamut = error > threshold
    estimate = {
        "filament_changes": changes,
        "layers": int(max_layers),
        "layer_height_mm": layer_height,
        "purge_mm3_assumption": request.hardware.purge_mm3_per_change,
        "purge_mm3": changes * request.hardware.purge_mm3_per_change,
        "material": usage,
        "mean_oklab_error": float(np.mean(error[image_mask])) if image_mask.any() else 0.0,
        "max_oklab_error": float(np.max(error[image_mask])) if image_mask.any() else 0.0,
        "gamut_fraction": float(np.mean(gamut[image_mask])) if image_mask.any() else 0.0,
        "gamut_threshold_oklab": threshold,
        "grid_n": grid_n,
        "shell_radius_mm": radius,
        "shape": "spherical-lithophane",
        "nozzle_mm": request.nozzle_mm,
        "clearance_mm": request.clearance_mm,
        "match_mode": request.match_mode,
        "cap": cap_profile.id,
        "cap_label": cap_profile.label,
        "time_proxy_minutes": round(8 + changes * 0.55 + max_layers * 0.35, 1),
        "time_proxy_note": "Proxy only: change count times a 33 second allowance, plus a small base. Not a slicer estimate.",
    }
    label = model.label if model.calibrated else "SIMULATED / UNCALIBRATED"
    if model.calibrated:
        label = "CALIBRATED FOR: " + getattr(model, "profile_note", "measured profile")
    return OrnamentResult(
        parts=parts,
        preview_srgb=np.clip(predicted, 0, 1),
        error=error,
        gamut_mask=gamut,
        estimate=estimate,
        calibration_label=label,
        calibrated=model.calibrated,
        notes=notes,
    )


def _lift_to_bed(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    copied = mesh.copy()
    delta = -float(copied.bounds[0, 2])
    if abs(delta) > 1e-9:
        copied.apply_translation([0, 0, delta])
    return copied


def print_groups(parts: list[Part]) -> dict[str, list[Part]]:
    groups: dict[str, list[Part]] = {}
    for part in parts:
        groups.setdefault(part.print_group, []).append(part)
    return groups


BED_MIN_MM = 1.0
BED_MAX_MM = 255.0
# The Bambu P1S 0.2 mm machine inherits the 18 × 28 mm front-left exclusion
# from the installed P1S 0.4 mm profile.
P1S_EXCLUDED_CORNER_WIDTH_MM = 18.0
P1S_EXCLUDED_CORNER_DEPTH_MM = 28.0


def pack_on_bed(parts: list[Part], gap: float = 4.0) -> dict[str, np.ndarray]:
    """Place a whole shell at once, giving every filament volume the same transform."""
    cursor_x = BED_MIN_MM + P1S_EXCLUDED_CORNER_WIDTH_MM
    cursor_y = BED_MIN_MM
    row_depth = 0.0
    placed: dict[str, np.ndarray] = {}
    for group in print_groups(parts).values():
        bounds = np.stack([part.print_pose.bounds for part in group])
        minimum, maximum = bounds[:, 0, :].min(axis=0), bounds[:, 1, :].max(axis=0)
        width, depth = maximum[:2] - minimum[:2]
        if cursor_x + width > BED_MAX_MM and row_depth > 0:
            cursor_y += row_depth + gap
            cursor_x = BED_MIN_MM
            if cursor_y <= P1S_EXCLUDED_CORNER_DEPTH_MM:
                cursor_x += P1S_EXCLUDED_CORNER_WIDTH_MM
            row_depth = 0.0
        matrix = np.eye(4)
        matrix[:2, 3] = (cursor_x, cursor_y) - minimum[:2]
        for part in group:
            placed[part.name] = matrix
        cursor_x += width + gap
        row_depth = max(row_depth, depth)
    return placed


def target_color_of(result: OrnamentResult) -> np.ndarray:
    """OKLab error is already on the result. Exposed for tests that inspect the preview."""

    return srgb_to_oklab(result.preview_srgb)


def mean_delta(result: OrnamentResult) -> float:
    return float(delta_e_oklab(srgb_to_oklab(result.preview_srgb), srgb_to_oklab(result.preview_srgb)).mean())
