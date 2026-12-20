"""Tree-light openings for the ornament cap.

Published lamp sizes are kept separate from the print clearance this app adds
so a bulb can slide in. Nothing here was measured on a particular string the
workshop owns. Match the label to the lamp in your hand.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# Extra diameter so the published size can enter a 0.2 mm FDM hole.
SLIDE_CLEARANCE_MM = 0.6
# Extra diameter for the socket seat. Smaller than the slide clearance because
# the socket should stop, not rattle through.
SEAT_CLEARANCE_MM = 0.4
# How far the socket bore runs down the neck. Not a measured socket length.
SEAT_DEPTH_MM = 8.0

DEFAULT_CAP = "mini-8.2"


@dataclass(frozen=True)
class CapProfile:
    id: str
    label: str
    detail: str
    kind: str
    passage_mm: float
    seat_mm: float
    seat_depth_mm: float
    lamp_length_mm: float | None = None


CAPS: dict[str, CapProfile] = {
    "mini-8.2": CapProfile(
        id="mini-8.2",
        label="Mini light, 8.2 mm socket",
        detail=(
            "The bulb passage is 6.2 mm, wide enough for a 5.6 mm T1¾ glass and a 5 mm pinched mini bulb. "
            "The socket seats in an 8.6 mm bore: a published 8.2 mm mini-light socket plus 0.4 mm clearance. "
            "Push the ornament onto the bulb so the glass hangs inside and the socket stops in the neck."
        ),
        kind="lamp",
        passage_mm=6.2,
        seat_mm=8.6,
        seat_depth_mm=SEAT_DEPTH_MM,
    ),
    "wedge-7": CapProfile(
        id="wedge-7",
        label="Metric wedge, 7 mm base",
        detail=(
            "The round part of a metric mini-light base is 7 mm. The seat is 7.4 mm and the bulb passage is 6.2 mm, "
            "so the glass enters the ball and the base stops in the neck."
        ),
        kind="lamp",
        passage_mm=6.2,
        seat_mm=7.4,
        seat_depth_mm=SEAT_DEPTH_MM,
    ),
    "e10": CapProfile(
        id="e10",
        label="E10 candle lamp, 12.7 mm glass",
        detail=(
            "Konstsmide-style E10 candle lamps are published at 12.7 mm across and 45 mm long, on a 10 mm screw base. "
            "The opening is 13.3 mm so that glass can pass into the ball. The screw is narrower and follows it. "
            "A hotter incandescent lamp can soften PLA; an LED lamp of this size is the safer choice."
        ),
        kind="lamp",
        passage_mm=13.3,
        seat_mm=13.3,
        seat_depth_mm=6.0,
        lamp_length_mm=45.0,
    ),
    "led-10": CapProfile(
        id="led-10",
        label="LED string lamp, 10 mm",
        detail=(
            "Some series LED tree lamps are published as a 10 mm by 33 mm body. "
            "The opening is 10.6 mm so that body can enter. If the socket behind it is wider, it stops on the rim."
        ),
        kind="lamp",
        passage_mm=10.6,
        seat_mm=10.6,
        seat_depth_mm=6.0,
        lamp_length_mm=33.0,
    ),
    "led-13.4": CapProfile(
        id="led-13.4",
        label="LED string lamp, 13.4 mm",
        detail=(
            "The larger series LED body is published as 13.4 mm by 35 mm. "
            "The opening is 14.0 mm so that body can enter."
        ),
        kind="lamp",
        passage_mm=14.0,
        seat_mm=14.0,
        seat_depth_mm=6.0,
        lamp_length_mm=35.0,
    ),
    "ribbon": CapProfile(
        id="ribbon",
        label="Ribbon hanger",
        detail="A 6 mm hole for a ribbon. It does not admit a tree-light bulb.",
        kind="ribbon",
        passage_mm=6.0,
        seat_mm=6.0,
        seat_depth_mm=3.2,
    ),
}


def require_cap(cap_id: str) -> CapProfile:
    found = CAPS.get(cap_id)
    if found is None:
        known = ", ".join(CAPS)
        raise ValueError(f"Unknown tree light '{cap_id}'. Choose one of: {known}.")
    return found


def opening_theta(radius_mm: float, profile: CapProfile) -> float:
    """Polar hole wide enough for the seat plus a plastic wall."""

    if profile.kind == "ribbon":
        return 0.32
    needed = (profile.seat_mm / 2.0 + 2.2) / float(radius_mm)
    if needed >= 0.92:
        raise ValueError("That light does not fit this diameter. Choose a larger ball or a smaller lamp.")
    return float(max(0.28, np.arcsin(min(needed, 1.0))))


def cap_catalog() -> list[dict]:
    return [
        {"id": profile.id, "label": profile.label, "detail": profile.detail}
        for profile in CAPS.values()
    ]
