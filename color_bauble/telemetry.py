"""Local structured logs for the color-bauble process.

Records go to stderr as one JSON object per line. There is no collector,
dashboard, or metric pipeline: this is a local design tool, and a dropped
log must not block a download. Photographs, filenames, and calibration pixel
values are not fields on these events.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

SERVICE = "color-bauble"
_SEVERITY = {"DEBUG": 5, "INFO": 9, "WARN": 13, "ERROR": 17}

# event_name -> (class, default severity)
EVENTS = {
    "color_bauble.preview.completed": ("operational", "INFO"),
    "color_bauble.preview.failed": ("operational", "ERROR"),
    "color_bauble.generate.completed": ("operational", "INFO"),
    "color_bauble.generate.failed": ("operational", "ERROR"),
    "color_bauble.calibration.target_completed": ("operational", "INFO"),
    "color_bauble.calibration.target_failed": ("operational", "ERROR"),
    "color_bauble.calibration.measure_completed": ("operational", "INFO"),
    "color_bauble.calibration.measure_failed": ("operational", "ERROR"),
    "color_bauble.shape.completed": ("operational", "INFO"),
    "color_bauble.shape.failed": ("operational", "ERROR"),
}

_ALLOWED_ATTRIBUTES = {
    "error.type",
    "match.mode",
    "nozzle.mm",
    "diameter.mm",
    "cap.id",
    "layer_height.mm",
    "calibrated",
    "filament.changes",
    "triangle.count",
    "duration.ms",
    "patch.count",
    "http.status",
}


def _clean(value: object) -> object:
    if isinstance(value, bool) or isinstance(value, int | float):
        return value
    text = str(value).replace("\r", " ").replace("\n", " ")
    return text[:160]


def emit(event_name: str, trace_id: str, attributes: dict | None = None, body: str = "", severity: str | None = None) -> None:
    if event_name not in EVENTS:
        raise KeyError(event_name)
    event_class, default_severity = EVENTS[event_name]
    level = severity or default_severity
    safe = {}
    for key, value in (attributes or {}).items():
        if key in _ALLOWED_ATTRIBUTES:
            safe[key] = _clean(value)
    record = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "severity_text": level,
        "severity_number": _SEVERITY[level],
        "event_name": event_name,
        "body": _clean(body)[:240],
        "trace_id": _clean(trace_id),
        "resource": {
            "service.namespace": "omnitechs",
            "service.name": SERVICE,
            "service.version": "0.1.0",
            "deployment.environment.name": "local",
        },
        "instrumentation.scope": {"name": "color_bauble.telemetry", "version": "1"},
        "attributes": {"event.class": event_class, **safe},
    }
    try:
        sys.stderr.write(json.dumps(record, separators=(",", ":")) + "\n")
    except OSError:
        return
