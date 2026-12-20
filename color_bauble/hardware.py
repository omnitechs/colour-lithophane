"""Printer, filament, and ornament defaults.

Placeholder pigment coefficients are not measurements. They exist so the
uncalibrated solver and the synthetic tests have a deterministic model.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


# Absorption per millimetre of thickness, rows = R,G,B sensor bands,
# columns = C,M,Y,W. These are development placeholders, not filament data.
PLACEHOLDER_ALPHA = (
    (6.5, 0.35, 0.30, 0.85),
    (0.30, 6.5, 0.35, 0.85),
    (0.35, 0.30, 6.5, 0.85),
)

STACK_ORDER = ("W", "C", "M", "Y", "W")
# Bottom (viewer / bed) to top (LED): front white skin, then C, M, Y,
# then the remaining white as a rear diffuser. The two W entries are split
# from the solved white thickness. See geometry docs.


@dataclass(frozen=True)
class HardwareProfile:
    printer: str = "Bambu Lab P1S"
    ams: bool = True
    nozzle_mm: float = 0.2
    layer_height_mm: float = 0.10
    first_layer_height_mm: float = 0.10
    filament_diameter_mm: float = 1.75
    filament_density_g_cm3: float = 1.24
    # Assumed purge volume per AMS material change. Not a measured P1S value.
    purge_mm3_per_change: float = 120.0
    filaments: dict[str, str] = field(
        default_factory=lambda: {
            "C": "Cyan translucent PLA (uncalibrated placeholder)",
            "M": "Magenta translucent PLA (uncalibrated placeholder)",
            "Y": "Yellow translucent PLA (uncalibrated placeholder)",
            "W": "White PLA (uncalibrated placeholder)",
        }
    )
    led: str = "White LED near the ornament center (type not measured)"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["calibration_state"] = "uncalibrated"
        data["pigment_coefficients"] = "placeholder-not-measured"
        return data


def layer_height_for_nozzle(nozzle_mm: float) -> float:
    if nozzle_mm <= 0.25:
        return 0.10
    return 0.20


def min_xy_feature_mm(nozzle_mm: float) -> float:
    return max(nozzle_mm, 0.2)
