"""Map ornament directions to a photograph.

Ornament axes: +Z is the front of the bauble, +Y is up (the hanging axis),
+X is right. The photograph is sampled along rays from the sphere center so
the studio view and the export share one mapping.

`wrap` covers the whole ball. `centered-front` keeps proportions near the
middle of the front. `hemisphere` covers the forward half.
"""

from __future__ import annotations

import numpy as np


def _rotate(x: np.ndarray, y: np.ndarray, degrees: float) -> tuple[np.ndarray, np.ndarray]:
    radians = np.deg2rad(degrees)
    cosine, sine = np.cos(radians), np.sin(radians)
    return x * cosine - y * sine, x * sine + y * cosine


def direction_to_uv(
    directions: np.ndarray,
    *,
    projection: str,
    zoom: float,
    pan_x: float,
    pan_y: float,
    rotation_deg: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return u, v in image space and a mask of directions the projection covers.

    u increases to the right, v increases downward. Both are 0..1 across the
    source image before cropping. Values outside 0..1 are outside the photo.
    """

    direction = np.asarray(directions, dtype=np.float64)
    norm = np.linalg.norm(direction, axis=-1, keepdims=True)
    direction = direction / np.maximum(norm, 1e-12)
    dx, dy, dz = direction[..., 0], direction[..., 1], direction[..., 2]
    zoom = max(float(zoom), 0.05)
    if projection == "centered-front":
        covered = dz > 0.08
        safe_z = np.where(covered, dz, 1.0)
        x = dx / safe_z
        y = dy / safe_z
        x, y = _rotate(x, y, rotation_deg)
        u = 0.5 + pan_x + x / (2.0 * zoom)
        v = 0.5 + pan_y - y / (2.0 * zoom)
        return u, v, covered
    if projection == "hemisphere":
        alpha = np.arccos(np.clip(dz, -1.0, 1.0))
        covered = alpha <= (np.pi / 2.0) + 1e-6
        hyp = np.hypot(dx, dy)
        scale = np.divide(alpha / (np.pi / 2.0), hyp, out=np.zeros_like(alpha), where=hyp > 1e-8)
        x = dx * scale
        y = dy * scale
        x, y = _rotate(x, y, rotation_deg)
        u = 0.5 + pan_x + x / (2.0 * zoom)
        v = 0.5 + pan_y - y / (2.0 * zoom)
        return u, v, covered
    if projection in {"equirectangular", "wrap"}:
        longitude = np.arctan2(dx, dz)
        latitude = np.arcsin(np.clip(dy, -1.0, 1.0))
        u = longitude / (2.0 * np.pi) + 0.5
        v = 0.5 - latitude / np.pi
        u = 0.5 + pan_x + (u - 0.5) / zoom
        v = 0.5 + pan_y + (v - 0.5) / zoom
        u, v = _rotate(u - 0.5, v - 0.5, rotation_deg)
        return u + 0.5, v + 0.5, np.ones(dx.shape, dtype=bool)
    raise ValueError(f"Unknown projection '{projection}'.")


def sample_image(
    image_srgb: np.ndarray,
    directions: np.ndarray,
    *,
    projection: str,
    zoom: float = 1.0,
    pan_x: float = 0.0,
    pan_y: float = 0.0,
    rotation_deg: float = 0.0,
    fill: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> np.ndarray:
    """Bilinear sample. `image_srgb` is HxWx3 in 0..1. Outside samples use `fill`."""

    image = np.asarray(image_srgb, dtype=np.float64)
    height, width = image.shape[:2]
    u, v, covered = direction_to_uv(
        directions,
        projection=projection,
        zoom=zoom,
        pan_x=pan_x,
        pan_y=pan_y,
        rotation_deg=rotation_deg,
    )
    x = u * (width - 1)
    y = v * (height - 1)
    x0 = np.floor(x).astype(np.int32)
    y0 = np.floor(y).astype(np.int32)
    x1 = x0 + 1
    y1 = y0 + 1
    inside = covered & (x0 >= 0) & (y0 >= 0) & (x1 < width) & (y1 < height)
    sample = np.broadcast_to(np.array(fill, dtype=np.float64), x.shape + (3,)).copy()
    if not np.any(inside):
        return sample
    wx = (x - x0)[..., None]
    wy = (y - y0)[..., None]
    ia = image[y0[inside], x0[inside]]
    ib = image[y0[inside], x1[inside]]
    ic = image[y1[inside], x0[inside]]
    id_ = image[y1[inside], x1[inside]]
    wxa = wx[inside]
    wya = wy[inside]
    sample[inside] = (
        ia * (1 - wxa) * (1 - wya)
        + ib * wxa * (1 - wya)
        + ic * (1 - wxa) * wya
        + id_ * wxa * wya
    )
    return sample


def medallion_directions(x_mm: np.ndarray, y_mm: np.ndarray, z_rel_mm: float) -> np.ndarray:
    """Directions from the sphere center through points on the medallion plane.

    `z_rel_mm` is the medallion plane's Z in ornament coordinates, where the
    sphere center is the origin and +Z points at the viewer.
    """

    x = np.asarray(x_mm, dtype=np.float64)
    y = np.asarray(y_mm, dtype=np.float64)
    z = np.full(x.shape, float(z_rel_mm), dtype=np.float64)
    stacked = np.stack([x, y, z], axis=-1)
    norm = np.linalg.norm(stacked, axis=-1, keepdims=True)
    return stacked / np.maximum(norm, 1e-12)
