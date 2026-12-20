"""Synthetic images for the color engine.

These are debugging targets. The Macbeth-like chart uses ordinary sRGB
swatches and is not a copy or measurement of an X-Rite ColorChecker.
"""

from __future__ import annotations

import numpy as np

SWATCHES = (
    (115, 82, 68),
    (194, 150, 130),
    (98, 122, 157),
    (87, 108, 67),
    (133, 128, 177),
    (103, 189, 170),
    (214, 126, 44),
    (80, 91, 166),
    (193, 90, 99),
    (94, 60, 108),
    (157, 188, 64),
    (224, 163, 46),
    (56, 61, 150),
    (70, 148, 73),
    (175, 54, 60),
    (231, 199, 31),
    (187, 86, 149),
    (8, 133, 161),
    (243, 243, 242),
    (200, 200, 200),
    (160, 160, 160),
    (122, 122, 121),
    (85, 85, 85),
    (52, 52, 52),
)


def solid(rgb: tuple[int, int, int], size: int = 64) -> np.ndarray:
    image = np.zeros((size, size, 3), dtype=np.uint8)
    image[:] = rgb
    return image


def rgb_gradient(size: int = 96) -> np.ndarray:
    x = np.linspace(0, 255, size, dtype=np.float64)
    y = np.linspace(0, 255, size, dtype=np.float64)
    xx, yy = np.meshgrid(x, y)
    image = np.zeros((size, size, 3), dtype=np.uint8)
    image[..., 0] = xx.astype(np.uint8)
    image[..., 1] = yy.astype(np.uint8)
    image[..., 2] = (255 - xx).astype(np.uint8)
    return image


def grayscale(size: int = 96) -> np.ndarray:
    ramp = np.linspace(0, 255, size, dtype=np.uint8)
    image = np.broadcast_to(ramp[None, :, None], (size, size, 3)).copy()
    return image


def color_wheel(size: int = 96) -> np.ndarray:
    axis = np.linspace(-1, 1, size)
    xx, yy = np.meshgrid(axis, axis)
    angle = (np.arctan2(yy, xx) + np.pi) / (2 * np.pi)
    radius = np.clip(np.hypot(xx, yy), 0, 1)
    hue = angle * 6.0
    sector = np.floor(hue).astype(np.int32)
    fraction = hue - sector
    r = np.zeros_like(angle)
    g = np.zeros_like(angle)
    b = np.zeros_like(angle)
    masks = [
        ((sector == 0) | (sector == 6), 1, 1 - fraction, 0),
        (sector == 1, fraction, 1, 0),
        (sector == 2, 0, 1, fraction),
        (sector == 3, 0, 1 - fraction, 1),
        (sector == 4, fraction, 0, 1),
        (sector == 5, 1, 0, 1 - fraction),
    ]
    for mask, rr, gg, bb in masks:
        r = np.where(mask, rr, r)
        g = np.where(mask, gg, g)
        b = np.where(mask, bb, b)
    image = np.stack([r, g, b], axis=-1)
    image *= radius[..., None]
    image = np.where(radius[..., None] <= 1.0, image, 0.0)
    return np.clip(image * 255, 0, 255).astype(np.uint8)


def macbeth_like(columns: int = 6) -> np.ndarray:
    patch = 24
    rows = int(np.ceil(len(SWATCHES) / columns))
    image = np.full((rows * patch, columns * patch, 3), 20, dtype=np.uint8)
    for index, rgb in enumerate(SWATCHES):
        row, col = divmod(index, columns)
        image[row * patch : (row + 1) * patch, col * patch : (col + 1) * patch] = rgb
    return image


PATTERNS = {
    "red": lambda: solid((220, 30, 40)),
    "green": lambda: solid((40, 180, 70)),
    "blue": lambda: solid((40, 70, 210)),
    "gradient": rgb_gradient,
    "grayscale": grayscale,
    "wheel": color_wheel,
    "macbeth": macbeth_like,
}
