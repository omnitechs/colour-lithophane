"""sRGB, OKLab, and the replaceable transmission color model.

The analytical model is a Beer-Lambert sensor-band approximation with
placeholder coefficients. It is labeled uncalibrated everywhere it is shown.
The LUT model interpolates measured patch colors and is the production path
once a calibration profile contains measurements.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from color_bauble.hardware import PLACEHOLDER_ALPHA

_M1 = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ],
    dtype=np.float64,
)
_M2 = np.array(
    [
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ],
    dtype=np.float64,
)
_M1_INV = np.linalg.inv(_M1)
_M2_INV = np.linalg.inv(_M2)


def srgb_to_linear(rgb: np.ndarray) -> np.ndarray:
    c = np.clip(np.asarray(rgb, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(linear: np.ndarray) -> np.ndarray:
    c = np.clip(np.asarray(linear, dtype=np.float64), 0.0, None)
    mapped = np.where(
        c <= 0.0031308,
        c * 12.92,
        1.055 * np.power(np.clip(c, 0.0, None), 1.0 / 2.4) - 0.055,
    )
    return np.clip(mapped, 0.0, 1.0)


def srgb_to_oklab(rgb: np.ndarray) -> np.ndarray:
    linear = srgb_to_linear(rgb)
    lms = linear @ _M1.T
    lms_c = np.cbrt(np.clip(lms, 0.0, None))
    return lms_c @ _M2.T


def oklab_to_srgb(lab: np.ndarray) -> np.ndarray:
    lab = np.asarray(lab, dtype=np.float64)
    lms_c = lab @ _M2_INV.T
    linear = np.power(lms_c, 3.0) @ _M1_INV.T
    return linear_to_srgb(linear)


def delta_e_oklab(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    diff = np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64)
    return np.linalg.norm(diff, axis=-1)


def adjust_srgb(
    rgb: np.ndarray,
    *,
    exposure: float = 0.0,
    contrast: float = 0.0,
    saturation: float = 0.0,
    gamma: float = 1.0,
    shadow: float = 0.0,
    highlight: float = 0.0,
) -> np.ndarray:
    """Reversible photo adjustments. Identity at the default arguments.

    The original image is never overwritten. Callers keep the source and pass
    these parameters again at export time.
    """

    linear = srgb_to_linear(rgb) * (2.0 ** float(exposure))
    if shadow:
        linear = linear + float(shadow) * (1.0 - np.clip(linear, 0.0, 1.0)) ** 2
    if highlight:
        over = np.maximum(linear - 0.6, 0.0)
        linear = linear - float(highlight) * over * over
    srgb = linear_to_srgb(np.clip(linear, 0.0, 1.0))
    srgb = (srgb - 0.5) * (1.0 + float(contrast)) + 0.5
    srgb = np.clip(srgb, 0.0, 1.0)
    if saturation:
        lab = srgb_to_oklab(srgb)
        lab = lab.copy()
        lab[..., 1:] *= 1.0 + float(saturation)
        srgb = np.clip(oklab_to_srgb(lab), 0.0, 1.0)
    if gamma != 1.0:
        srgb = np.clip(srgb, 0.0, 1.0) ** float(gamma)
    return np.clip(srgb, 0.0, 1.0)


@dataclass(frozen=True)
class MaterialRecipe:
    layers: tuple[int, int, int, int]  # C, M, Y, W

    @property
    def key(self) -> str:
        c, m, y, w = self.layers
        return f"C{c}_M{m}_Y{y}_W{w}"


class ColorModel:
    """Predict transmitted sRGB and search printable CMYW layer counts."""

    calibrated: bool
    label: str

    def predict_srgb(self, layers: np.ndarray, layer_height_mm: float) -> np.ndarray:
        raise NotImplementedError

    def find_best(
        self,
        target_srgb: np.ndarray,
        *,
        layer_height_mm: float,
        min_layers: int,
        max_layers: int,
        mode: str,
        skin_layers: int,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Return integer layers (..., 4) and OKLab error (...,)."""

        raise NotImplementedError


class AnalyticalColorModel(ColorModel):
    calibrated = False
    label = "SIMULATED / UNCALIBRATED"

    def __init__(self, alpha: np.ndarray | None = None) -> None:
        self.alpha = np.array(PLACEHOLDER_ALPHA if alpha is None else alpha, dtype=np.float64)
        self._cache: dict[tuple, tuple[np.ndarray, np.ndarray, cKDTree]] = {}

    def predict_linear(self, thickness_mm: np.ndarray) -> np.ndarray:
        density = np.asarray(thickness_mm, dtype=np.float64) @ self.alpha.T
        return np.exp(-np.clip(density, 0.0, 40.0))

    def predict_srgb(self, layers: np.ndarray, layer_height_mm: float) -> np.ndarray:
        thickness = np.asarray(layers, dtype=np.float64) * float(layer_height_mm)
        return linear_to_srgb(self.predict_linear(thickness))

    def _grid(self, min_layers: int, max_layers: int, step: int, skin_layers: int, layer_height_mm: float):
        key = (min_layers, max_layers, step, skin_layers, round(layer_height_mm, 5), self.alpha.tobytes())
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        levels = list(range(0, max_layers + 1, step))
        grid = np.stack(np.meshgrid(levels, levels, levels, levels, indexing="ij"), axis=-1)
        grid = grid.reshape(-1, 4).astype(np.int16)
        total = grid.sum(axis=1)
        # White includes the mandatory viewer-side skin.
        mask = (total >= min_layers) & (total <= max_layers) & (grid[:, 3] >= skin_layers)
        grid = grid[mask]
        if grid.size == 0:
            raise ValueError("No printable CMYW combination fits the thickness limits.")
        pred = self.predict_srgb(grid, layer_height_mm)
        lab = srgb_to_oklab(pred)
        tree = cKDTree(lab)
        cached = (grid, lab, tree)
        self._cache[key] = cached
        return cached

    def find_best(
        self,
        target_srgb: np.ndarray,
        *,
        layer_height_mm: float,
        min_layers: int,
        max_layers: int,
        mode: str,
        skin_layers: int,
    ) -> tuple[np.ndarray, np.ndarray]:
        step = 2 if mode == "fast" else 1
        # Keep the step from skipping the skin constraint.
        if skin_layers % step != 0:
            step = 1
        grid, lab, tree = self._grid(min_layers, max_layers, step, skin_layers, layer_height_mm)
        target = np.asarray(target_srgb, dtype=np.float64)
        flat = target.reshape(-1, 3)
        target_lab = srgb_to_oklab(flat)
        _dist, index = tree.query(target_lab, k=1)
        chosen = grid[np.asarray(index, dtype=np.int64)]
        error = delta_e_oklab(target_lab, lab[np.asarray(index, dtype=np.int64)])
        shape = target.shape[:-1]
        return chosen.reshape(shape + (4,)), error.reshape(shape)


@dataclass(frozen=True)
class MeasuredPatch:
    layers: tuple[int, int, int, int]
    rgb: tuple[float, float, float]  # sRGB 0..1


class LutColorModel(ColorModel):
    """Interpolate a measured calibration set.

    FAST returns the nearest printable measured patch in OKLab, or fits the
    nearest measured recipe to the print limits if no patch fits.
    BALANCED and BEST fit layer counts by inverse-distance weighting in OKLab,
    then search a small integer neighborhood with an IDW predictor in CMYW
    space. BEST uses a wider neighborhood. Thicknesses snap to integers the
    printer can reproduce. Unmeasured recipes are not invented as data; the
    predictor only interpolates patches that were supplied.
    """

    calibrated = True
    label = "CALIBRATED"

    def __init__(self, patches: list[MeasuredPatch], profile_note: str) -> None:
        if len(patches) < 8:
            raise ValueError("A LUT model needs at least 8 measured patches.")
        self.profile_note = profile_note
        self.layers = np.array([p.layers for p in patches], dtype=np.float64)
        self.rgb = np.array([p.rgb for p in patches], dtype=np.float64)
        self.lab = srgb_to_oklab(self.rgb)
        self.tree = cKDTree(self.lab)

    def predict_srgb(self, layers: np.ndarray, layer_height_mm: float) -> np.ndarray:
        del layer_height_mm  # Measurements already include the printed thickness.
        query = np.asarray(layers, dtype=np.float64)
        flat = query.reshape(-1, 4)
        return self._idw_rgb(flat).reshape(query.shape[:-1] + (3,))

    def _idw_rgb(self, layers: np.ndarray, k: int = 8, power: float = 2.0) -> np.ndarray:
        delta = layers[:, None, :] - self.layers[None, :, :]
        dist = np.linalg.norm(delta, axis=-1)
        exact = dist.min(axis=1) < 1e-8
        k_use = min(k, self.layers.shape[0])
        nearest = np.argpartition(dist, k_use - 1, axis=1)[:, :k_use]
        nd = np.take_along_axis(dist, nearest, axis=1)
        weight = 1.0 / np.maximum(nd, 1e-6) ** power
        weight /= weight.sum(axis=1, keepdims=True)
        colors = self.rgb[nearest]
        pred = (colors * weight[..., None]).sum(axis=1)
        if np.any(exact):
            exact_index = dist.argmin(axis=1)
            pred[exact] = self.rgb[exact_index[exact]]
        return np.clip(pred, 0.0, 1.0)

    def find_best(
        self,
        target_srgb: np.ndarray,
        *,
        layer_height_mm: float,
        min_layers: int,
        max_layers: int,
        mode: str,
        skin_layers: int,
    ) -> tuple[np.ndarray, np.ndarray]:
        del layer_height_mm
        if not 0 <= min_layers <= max_layers or not 0 <= skin_layers <= max_layers:
            raise ValueError("No printable CMYW combination fits the thickness limits.")
        target = np.asarray(target_srgb, dtype=np.float64)
        flat = target.reshape(-1, 3)
        target_lab = srgb_to_oklab(flat)
        if mode == "fast":
            recipes = np.rint(self.layers)
            totals = recipes.sum(axis=1)
            printable = (totals >= min_layers) & (totals <= max_layers) & (recipes[:, 3] >= skin_layers)
            printable &= (recipes >= 0).all(axis=1)
            if printable.any():
                _, index = cKDTree(self.lab[printable]).query(target_lab)
                chosen = recipes[printable][index].astype(np.int16)
            else:
                _, index = self.tree.query(target_lab)
                chosen = self._fit_layers(self.layers[index], min_layers, max_layers, skin_layers)
        else:
            dist, index = self.tree.query(target_lab, k=min(8, len(self.layers)))
            weight = 1.0 / np.maximum(dist, 1e-6) ** 2
            weight /= weight.sum(axis=1, keepdims=True)
            estimate = (self.layers[index] * weight[..., None]).sum(axis=1)
            radius = 1 if mode == "balanced" else 2
            chosen = self._search_neighborhood(
                estimate, target_lab, min_layers, max_layers, skin_layers, radius
            )
        pred = self.predict_srgb(chosen, 1.0)
        error = delta_e_oklab(target_lab, srgb_to_oklab(pred))
        shape = target.shape[:-1]
        return chosen.reshape(shape + (4,)), error.reshape(shape)

    @staticmethod
    def _fit_layers(
        estimate: np.ndarray, min_layers: int, max_layers: int, skin_layers: int
    ) -> np.ndarray:
        """Reserve the outer skin and fit the remaining recipe to the thickness budget."""
        layers = np.maximum(np.rint(estimate), 0)
        layers[:, 3] = np.maximum(layers[:, 3] - skin_layers, 0)
        scale = np.minimum(1, (max_layers - skin_layers) / np.maximum(layers.sum(axis=1), 1))
        layers = np.floor(layers * scale[:, None]).astype(np.int16)
        layers[:, 3] += skin_layers
        layers[:, 3] += np.maximum(min_layers - layers.sum(axis=1), 0)
        return layers

    def _search_neighborhood(
        self,
        estimate: np.ndarray,
        target_lab: np.ndarray,
        min_layers: int,
        max_layers: int,
        skin_layers: int,
        radius: int,
    ) -> np.ndarray:
        base = self._fit_layers(estimate, min_layers, max_layers, skin_layers)
        offsets = np.arange(-radius, radius + 1, dtype=np.int16)
        # 5^4 = 625 at radius 2. Evaluate per pixel in chunks.
        grid = np.stack(np.meshgrid(offsets, offsets, offsets, offsets, indexing="ij"), -1)
        grid = grid.reshape(-1, 4)
        chosen = np.empty_like(base)
        chunk = 256
        for start in range(0, base.shape[0], chunk):
            block = base[start : start + chunk]
            candidates = block[:, None, :] + grid[None, :, :]
            total = candidates.sum(axis=-1)
            valid = (
                (candidates >= 0).all(axis=-1)
                & (candidates[:, :, 3] >= skin_layers)
                & (total >= min_layers)
                & (total <= max_layers)
            )
            pred = self._idw_rgb(candidates.reshape(-1, 4)).reshape(candidates.shape[0], candidates.shape[1], 3)
            err = delta_e_oklab(pred, target_lab[start : start + chunk, None, :])
            err = np.where(valid, err, 1e6)
            best = err.argmin(axis=1)
            chosen[start : start + chunk] = candidates[np.arange(block.shape[0]), best]
        return chosen


def split_white_layers(layers: np.ndarray, skin_layers: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Split solved (C,M,Y,W) into print order: skin W, C, M, Y, rear W."""

    c = layers[..., 0].astype(np.int16)
    m = layers[..., 1].astype(np.int16)
    y = layers[..., 2].astype(np.int16)
    w = layers[..., 3].astype(np.int16)
    skin = np.minimum(w, skin_layers).astype(np.int16)
    # If a pixel was forced to carry the skin, keep at least `skin_layers`
    # on every printed pixel. Callers already constrain the solver.
    skin = np.maximum(skin, np.minimum(w, skin_layers))
    rear = (w - skin).astype(np.int16)
    return skin, c, m, y, rear
