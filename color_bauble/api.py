"""Local HTTP adapter. The engine does not import this module."""

from __future__ import annotations

import base64
import io
import json
import time
import uuid
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from PIL import Image

from color_bauble import __version__
from color_bauble.caps import DEFAULT_CAP, cap_catalog, require_cap
from color_bauble.calibration import (
    load_profile,
    measure_photograph,
    new_profile,
)
from color_bauble.exporting import export_calibration_target, export_zip
from color_bauble.hardware import HardwareProfile
from color_bauble.ornament import OrnamentRequest, build_ornament
from color_bauble.patterns import PATTERNS
from color_bauble.telemetry import emit
from color_bauble.viewshape import view_shells

app = FastAPI(title="Color Bauble", version=__version__)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

_MAX_IMAGE_BYTES = 20 * 1024 * 1024


def _trace() -> str:
    return uuid.uuid4().hex


def _load_rgb(upload: UploadFile | None) -> np.ndarray | None:
    if upload is None:
        return None
    raw = upload.file.read(_MAX_IMAGE_BYTES + 1)
    if len(raw) > _MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image must be 20 MB or smaller.")
    if not raw:
        raise HTTPException(status_code=400, detail="The image file is empty.")
    try:
        image = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception as exc:  # Pillow raises several decode errors.
        raise HTTPException(status_code=400, detail="Upload a JPEG, PNG, or WebP photograph.") from exc
    image.thumbnail((1600, 1600))
    return np.asarray(image, dtype=np.uint8)


def _png(array: np.ndarray) -> str:
    image = Image.fromarray(np.clip(array * 255.0, 0, 255).astype(np.uint8), "RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    import base64

    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _gamut_png(preview: np.ndarray, mask: np.ndarray) -> str:
    painted = np.clip(preview.copy(), 0, 1)
    painted[mask] = (0.85, 0.15, 0.12)
    return _png(painted)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "color-bauble", "version": __version__}


@app.get("/api/defaults")
def defaults() -> dict:
    hardware = HardwareProfile()
    return {
        "hardware": hardware.to_dict(),
        "diameters_mm": [60, 70, 80, 90, 100, 120],
        "nozzles_mm": [0.2, 0.4],
        "clearance_mm": {"min": 0.15, "max": 0.5, "default": 0.25},
        "projections": ["wrap", "centered-front", "hemisphere", "equirectangular"],
        "match_modes": ["fast", "balanced", "best"],
        "caps": cap_catalog(),
        "default_cap": DEFAULT_CAP,
        "color_status": "SIMULATED / UNCALIBRATED",
    }


def _b64(array: np.ndarray, dtype: str) -> str:
    packed = np.ascontiguousarray(array, dtype=dtype)
    return base64.b64encode(packed.tobytes()).decode("ascii")


@app.get("/api/shape")
def shape(diameter_mm: float = 90, cap: str = DEFAULT_CAP) -> JSONResponse:
    """Outer shells for the orbit view. Little-endian positions, indices, and photo mask."""

    trace_id = _trace()
    started = time.perf_counter()
    try:
        require_cap(cap)
        built = view_shells(diameter_mm, cap)
        triangles = sum(len(part["indices"]) // 3 for part in built["parts"])
        emit(
            "color_bauble.shape.completed",
            trace_id,
            {
                "diameter.mm": diameter_mm,
                "cap.id": cap,
                "triangle.count": triangles,
                "duration.ms": round((time.perf_counter() - started) * 1000),
            },
            body="Ornament shape built for the view",
        )
        return JSONResponse(
            {
                "trace_id": trace_id,
                "radius_mm": built["radius_mm"],
                "wall_mm": built["wall_mm"],
                "frame": built["frame"],
                "parts": [
                    {
                        "name": part["name"],
                        "positions": _b64(part["positions"], "<f4"),
                        "indices": _b64(part["indices"], "<u4"),
                        "photo": _b64(part["photo"], "u1"),
                    }
                    for part in built["parts"]
                ],
            }
        )
    except ValueError as exc:
        emit(
            "color_bauble.shape.failed",
            trace_id,
            {"error.type": "validation", "http.status": 400, "diameter.mm": diameter_mm, "cap.id": cap},
            body="Shape rejected",
            severity="WARN",
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        emit(
            "color_bauble.shape.failed",
            trace_id,
            {"error.type": "internal", "http.status": 500},
            body="Shape failed",
        )
        raise HTTPException(status_code=500, detail=f"Shape failed. Reference {trace_id}.") from exc


@app.get("/api/patterns/{name}")
def pattern(name: str) -> Response:
    builder = PATTERNS.get(name)
    if builder is None:
        raise HTTPException(status_code=404, detail="Unknown pattern.")
    image = Image.fromarray(builder(), "RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return Response(content=buffer.getvalue(), media_type="image/png")


@app.post("/api/preview")
async def preview(
    image: UploadFile = File(...),
    back_image: UploadFile | None = File(None),
    calibration_json: str | None = Form(None),
    diameter_mm: float = Form(90),
    nozzle_mm: float = Form(0.2),
    layer_height_mm: float = Form(0),
    clearance_mm: float = Form(0.25),
    min_shell_mm: float = Form(0.8),
    max_shell_mm: float = Form(1.6),
    match_mode: str = Form("balanced"),
    projection: str = Form("wrap"),
    zoom: float = Form(1),
    pan_x: float = Form(0),
    pan_y: float = Form(0),
    rotation_deg: float = Form(0),
    exposure: float = Form(0),
    contrast: float = Form(0),
    saturation: float = Form(0),
    gamma: float = Form(1),
    shadow: float = Form(0),
    highlight: float = Form(0),
    text: str = Form(""),
    cap: str = Form(DEFAULT_CAP),
    grid_n: int = Form(36),
) -> JSONResponse:
    trace_id = _trace()
    started = time.perf_counter()
    try:
        front = _load_rgb(image)
        back = _load_rgb(back_image) if back_image is not None else None
        profile = load_profile(calibration_json) if calibration_json else None
        layer = layer_height_mm or (0.10 if nozzle_mm <= 0.25 else 0.20)
        request = OrnamentRequest(
            diameter_mm=diameter_mm,
            nozzle_mm=nozzle_mm,
            layer_height_mm=layer,
            clearance_mm=clearance_mm,
            min_shell_mm=min_shell_mm,
            max_shell_mm=max_shell_mm,
            match_mode=match_mode,
            projection=projection,
            zoom=zoom,
            pan_x=pan_x,
            pan_y=pan_y,
            rotation_deg=rotation_deg,
            exposure=exposure,
            contrast=contrast,
            saturation=saturation,
            gamma=gamma,
            shadow=shadow,
            highlight=highlight,
            text=text,
            cap=cap,
            grid_n=grid_n,
            hardware=HardwareProfile(nozzle_mm=nozzle_mm, layer_height_mm=layer, first_layer_height_mm=layer),
        )
        result = build_ornament(front, request, back_srgb=back, calibration=profile)
        emit(
            "color_bauble.preview.completed",
            trace_id,
            {
                "match.mode": match_mode,
                "nozzle.mm": nozzle_mm,
                "diameter.mm": diameter_mm,
                "calibrated": result.calibrated,
                "filament.changes": result.estimate["filament_changes"],
                "duration.ms": round((time.perf_counter() - started) * 1000),
            },
            body="Printable color preview solved",
        )
        return JSONResponse(
            {
                "trace_id": trace_id,
                "label": result.calibration_label,
                "calibrated": result.calibrated,
                "preview_png": _png(result.preview_srgb),
                "gamut_png": _gamut_png(result.preview_srgb, result.gamut_mask),
                "estimate": result.estimate,
                "notes": result.notes,
            }
        )
    except HTTPException:
        raise
    except ValueError as exc:
        emit(
            "color_bauble.preview.failed",
            trace_id,
            {"error.type": "validation", "http.status": 400},
            body="Preview rejected",
            severity="WARN",
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        emit(
            "color_bauble.preview.failed",
            trace_id,
            {"error.type": "internal", "http.status": 500},
            body="Preview failed",
        )
        raise HTTPException(status_code=500, detail=f"Preview failed. Reference {trace_id}.") from exc


@app.post("/api/generate")
async def generate(
    image: UploadFile = File(...),
    back_image: UploadFile | None = File(None),
    calibration_json: str | None = Form(None),
    diameter_mm: float = Form(90),
    nozzle_mm: float = Form(0.2),
    layer_height_mm: float = Form(0),
    clearance_mm: float = Form(0.25),
    min_shell_mm: float = Form(0.8),
    max_shell_mm: float = Form(1.6),
    match_mode: str = Form("balanced"),
    projection: str = Form("wrap"),
    zoom: float = Form(1),
    pan_x: float = Form(0),
    pan_y: float = Form(0),
    rotation_deg: float = Form(0),
    exposure: float = Form(0),
    contrast: float = Form(0),
    saturation: float = Form(0),
    gamma: float = Form(1),
    shadow: float = Form(0),
    highlight: float = Form(0),
    text: str = Form(""),
    cap: str = Form(DEFAULT_CAP),
    grid_n: int = Form(0),
) -> Response:
    trace_id = _trace()
    started = time.perf_counter()
    try:
        front = _load_rgb(image)
        back = _load_rgb(back_image) if back_image is not None else None
        profile = load_profile(calibration_json) if calibration_json else None
        layer = layer_height_mm or (0.10 if nozzle_mm <= 0.25 else 0.20)
        request = OrnamentRequest(
            diameter_mm=diameter_mm,
            nozzle_mm=nozzle_mm,
            layer_height_mm=layer,
            clearance_mm=clearance_mm,
            min_shell_mm=min_shell_mm,
            max_shell_mm=max_shell_mm,
            match_mode=match_mode,
            projection=projection,
            zoom=zoom,
            pan_x=pan_x,
            pan_y=pan_y,
            rotation_deg=rotation_deg,
            exposure=exposure,
            contrast=contrast,
            saturation=saturation,
            gamma=gamma,
            shadow=shadow,
            highlight=highlight,
            text=text,
            cap=cap,
            grid_n=grid_n or None,
            hardware=HardwareProfile(nozzle_mm=nozzle_mm, layer_height_mm=layer, first_layer_height_mm=layer),
        )
        result = build_ornament(front, request, back_srgb=back, calibration=profile)
        payload = export_zip(result)
        triangles = sum(len(part.assembly.faces) for part in result.parts)
        emit(
            "color_bauble.generate.completed",
            trace_id,
            {
                "match.mode": match_mode,
                "nozzle.mm": nozzle_mm,
                "diameter.mm": diameter_mm,
                "cap.id": cap,
                "layer_height.mm": layer,
                "calibrated": result.calibrated,
                "filament.changes": result.estimate["filament_changes"],
                "triangle.count": triangles,
                "duration.ms": round((time.perf_counter() - started) * 1000),
            },
            body="Ornament meshes exported",
        )
        return Response(
            content=payload,
            media_type="application/zip",
            headers={
                "Content-Disposition": 'attachment; filename="color-bauble.zip"',
                "X-Trace-Id": trace_id,
                "X-Color-Status": result.calibration_label,
            },
        )
    except HTTPException:
        raise
    except ValueError as exc:
        emit(
            "color_bauble.generate.failed",
            trace_id,
            {"error.type": "validation", "http.status": 400},
            body="Generate rejected",
            severity="WARN",
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        emit(
            "color_bauble.generate.failed",
            trace_id,
            {"error.type": "internal", "http.status": 500},
            body="Generate failed",
        )
        raise HTTPException(status_code=500, detail=f"Generate failed. Reference {trace_id}.") from exc


@app.post("/api/calibration/target")
def calibration_target(nozzle_mm: float = 0.2, layer_height_mm: float = 0.10) -> Response:
    trace_id = _trace()
    profile = new_profile(nozzle_mm=nozzle_mm, layer_height_mm=layer_height_mm)
    try:
        package = export_calibration_target(profile)
    except Exception as exc:
        emit(
            "color_bauble.calibration.target_failed",
            trace_id,
            {"error.type": "internal", "http.status": 500},
            body="Calibration target export failed",
        )
        raise HTTPException(
            status_code=500, detail=f"Calibration target export failed. Reference {trace_id}.",
            headers={"X-Trace-Id": trace_id},
        ) from exc
    emit(
        "color_bauble.calibration.target_completed",
        trace_id,
        {"patch.count": len(profile["patches"]), "nozzle.mm": nozzle_mm, "layer_height.mm": layer_height_mm},
        body="Calibration plate exported",
    )
    return Response(
        content=package,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="calibration-target.zip"', "X-Trace-Id": trace_id},
    )


@app.post("/api/calibration/measure")
async def calibration_measure(
    image: UploadFile = File(...),
    profile_json: str = Form(...),
    plate_json: str = Form(...),
    corners_json: str = Form(...),
) -> JSONResponse:
    trace_id = _trace()
    try:
        photograph = _load_rgb(image)
        profile = load_profile(profile_json)
        plate = json.loads(plate_json)
        corners = json.loads(corners_json)
        updated = measure_photograph(profile, photograph, corners, plate=plate)
        emit(
            "color_bauble.calibration.measure_completed",
            trace_id,
            {"patch.count": sum(1 for patch in updated["patches"] if patch.get("rgb")), "calibrated": updated["status"] == "measured"},
            body="Calibration photograph sampled",
        )
        return JSONResponse({"trace_id": trace_id, "profile": updated})
    except HTTPException:
        raise
    except ValueError as exc:
        emit(
            "color_bauble.calibration.measure_failed",
            trace_id,
            {"error.type": "validation", "http.status": 400},
            body="Calibration measure rejected",
            severity="WARN",
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        emit(
            "color_bauble.calibration.measure_failed",
            trace_id,
            {"error.type": "internal", "http.status": 500},
            body="Calibration measure failed",
        )
        raise HTTPException(status_code=500, detail=f"Measurement failed. Reference {trace_id}.") from exc
