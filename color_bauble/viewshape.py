"""Outer shell the studio can turn, without solving filament colors.

The meshes are the same hemispheres the exporter builds: a top half with the
hanging neck and ribbon hole, and a bottom half. Wall thickness here is only
so the seam and the hole read as a solid. It is not the CMYW stack.
"""

from __future__ import annotations

import numpy as np
import trimesh

from color_bauble.caps import DEFAULT_CAP, opening_theta, require_cap
from color_bauble.meshes import hemisphere_channel_mesh

WALL_MM = 1.6
FLANGE_WIDTH_MM = 2.4
FLANGE_DROP_MM = 2.0



def _rotation_x(degrees: float) -> np.ndarray:
    radians = np.deg2rad(degrees)
    cosine, sine = np.cos(radians), np.sin(radians)
    matrix = np.eye(4)
    matrix[1, 1] = cosine
    matrix[1, 2] = -sine
    matrix[2, 1] = sine
    matrix[2, 2] = cosine
    return matrix


def _orient(mesh: trimesh.Trimesh, *, hemisphere: str) -> trimesh.Trimesh:
    copied = mesh.copy()
    if hemisphere == "bottom":
        copied.vertices[:, 1] *= -1
        if copied.volume < 0:
            copied.invert()
        copied.apply_transform(_rotation_x(90))
    else:
        copied.apply_transform(_rotation_x(-90))
    return copied


def view_shells(diameter_mm: float, cap_id: str = DEFAULT_CAP) -> dict:
    """Assembly-frame shells in millimeters. +Y is up, +Z is the front."""

    diameter = float(diameter_mm)
    if diameter < 50 or diameter > 160:
        raise ValueError("Diameter must stay between 50 and 160 mm.")
    radius = diameter / 2.0
    profile = require_cap(cap_id)
    n_theta, n_phi = 36, 72
    outer = np.full((n_theta, n_phi), radius, dtype=np.float64)
    inner = np.full((n_theta, n_phi), radius - WALL_MM, dtype=np.float64)
    shared = dict(
        theta_max=np.pi / 2.0,
        center_z=0.0,
        flange_width=FLANGE_WIDTH_MM,
        flange_drop=FLANGE_DROP_MM,
    )
    top = _orient(
        hemisphere_channel_mesh(
            inner,
            outer,
            theta_min=opening_theta(radius, profile),
            cap=True,
            cap_id=profile.id,
            **shared,
        ),
        hemisphere="top",
    )
    bottom = _orient(
        hemisphere_channel_mesh(inner, outer, theta_min=0.0, cap=False, **shared),
        hemisphere="bottom",
    )
    # A hairline gap keeps the two outer surfaces from flickering where they meet.
    top.vertices[:, 1] += 0.2
    bottom.vertices[:, 1] -= 0.2

    def pack(name: str, mesh: trimesh.Trimesh) -> dict:
        positions = np.asarray(mesh.vertices, dtype=np.float64)
        # Undo the display gap before deciding which vertices sit on the sphere.
        adjusted = positions.copy()
        adjusted[:, 1] -= 0.2 if name == "top" else -0.2
        length = np.linalg.norm(adjusted, axis=1)
        on_shell = (length >= radius - WALL_MM - 0.5) & (length <= radius + 0.45)
        return {
            "name": name,
            "positions": positions,
            "indices": np.asarray(mesh.faces, dtype=np.int64).reshape(-1),
            "photo": on_shell.astype(np.uint8),
        }

    return {
        "radius_mm": radius,
        "wall_mm": WALL_MM,
        "frame": "y-up-z-front-mm",
        "cap": profile.id,
        "cap_label": profile.label,
        "parts": [pack("top", top), pack("bottom", bottom)],
    }
