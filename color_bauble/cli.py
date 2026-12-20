"""Command line adapter. Example:

python generate.py --image family.jpg --diameter 90 --mode hemisphere --nozzle 0.2 --output family-ornament.3mf
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from color_bauble.calibration import load_profile
from color_bauble.caps import CAPS, DEFAULT_CAP
from color_bauble.exporting import export_zip
from color_bauble.hardware import HardwareProfile, layer_height_for_nozzle
from color_bauble.ornament import OrnamentRequest, build_ornament
from color_bauble.patterns import PATTERNS


def _load(path: str) -> np.ndarray:
    if path in PATTERNS:
        return PATTERNS[path]()
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.uint8)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a full-color backlit Christmas bauble.")
    parser.add_argument("--image", required=True, help="Photograph, or a pattern name: red, green, blue, gradient, grayscale, wheel, macbeth.")
    parser.add_argument("--back-image", default=None)
    parser.add_argument("--diameter", type=float, default=90)
    parser.add_argument("--mode", choices=["hemisphere", "full"], default="hemisphere")
    parser.add_argument("--calibration", default=None, help="Measured calibration JSON. Omit for the uncalibrated model.")
    parser.add_argument("--nozzle", type=float, default=0.2, choices=[0.2, 0.4])
    parser.add_argument("--layer-height", type=float, default=None)
    parser.add_argument("--clearance", type=float, default=0.25)
    parser.add_argument("--match", choices=["fast", "balanced", "best"], default="balanced")
    parser.add_argument("--projection", choices=["wrap", "centered-front", "hemisphere", "equirectangular"], default="wrap")
    parser.add_argument("--cap", choices=list(CAPS), default=DEFAULT_CAP, help="Tree-light opening. The lamp enters the ball.")
    parser.add_argument("--text", default="")
    parser.add_argument("--output", required=True, help="Zip path. A .3mf suffix is accepted and still writes the zip next to a print 3MF inside it.")
    args = parser.parse_args(argv)
    if args.mode == "full" and not args.back_image:
        print("The photograph wraps both halves. A second image is not required.", file=sys.stderr)
    layer = args.layer_height or layer_height_for_nozzle(args.nozzle)
    profile = None
    if args.calibration:
        profile = load_profile(Path(args.calibration).read_text(encoding="utf-8"))
    request = OrnamentRequest(
        diameter_mm=args.diameter,
        nozzle_mm=args.nozzle,
        layer_height_mm=layer,
        clearance_mm=args.clearance,
        match_mode=args.match,
        projection=args.projection,
        text=args.text,
        cap=args.cap,
        hardware=HardwareProfile(nozzle_mm=args.nozzle, layer_height_mm=layer, first_layer_height_mm=layer),
    )
    front = _load(args.image)
    back = _load(args.back_image) if args.back_image else (_load(args.image) if args.mode == "full" else None)
    result = build_ornament(front, request, back_srgb=back, calibration=profile)
    payload = export_zip(result)
    destination = Path(args.output)
    if destination.suffix.lower() == ".3mf":
        destination = destination.with_suffix(".zip")
    destination.write_bytes(payload)
    print(result.calibration_label)
    print(
        f"Filament changes: {result.estimate['filament_changes']}. "
        f"Mean OKLab error: {result.estimate['mean_oklab_error']:.3f}."
    )
    print(f"Wrote {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
