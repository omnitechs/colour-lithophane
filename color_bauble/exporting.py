"""STL and 3MF export.

Vertices in `assembly` share one ornament frame, so the shells, medallion, and
lock ring line up when imported at the origin. The print 3MF moves each part
onto the bed with a build-item transform per print group. A hemisphere's
filament meshes are components of that one object.
"""

from __future__ import annotations

import io
import json
import zipfile
from xml.sax.saxutils import escape

import numpy as np
import trimesh

from color_bauble.calibration import build_calibration_plate, save_profile
from color_bauble.ornament import BED_MAX_MM, OrnamentResult, Part, pack_on_bed, print_groups

_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>
</Types>
"""

_RELS = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>
</Relationships>
"""

_DISPLAY = {
    "C": ("Cyan", "#00AEEF"),
    "M": ("Magenta", "#EC008C"),
    "Y": ("Yellow", "#F4EE2A"),
    "W": ("White", "#F4F1EA"),
}


def _stl_bytes(mesh: trimesh.Trimesh) -> bytes:
    data = mesh.export(file_type="stl")
    if isinstance(data, str):
        return data.encode("utf-8")
    return bytes(data)


def _matrix_attribute(matrix: np.ndarray) -> str:
    # 3MF row-major 3x4? The core spec stores m00 m01 m02 m10 m11 m12 m20 m21 m22 m30 m31 m32
    # with translation in the last three values. trimesh matrices are 4x4.
    m = np.asarray(matrix, dtype=np.float64)
    values = [
        m[0, 0], m[0, 1], m[0, 2],
        m[1, 0], m[1, 1], m[1, 2],
        m[2, 0], m[2, 1], m[2, 2],
        m[0, 3], m[1, 3], m[2, 3],
    ]
    return " ".join(f"{value:.6f}" for value in values)


def _model_xml(parts: list[Part], transforms: dict[str, np.ndarray], color_status: str) -> str:
    # Bambu Studio's standard 3MF importer maps a colour group to filaments.
    colors = "".join(f'<m:color color="{color}"/>' for _, color in _DISPLAY.values())
    objects = []
    items = []
    object_id = 2
    material_index = {material: index for index, material in enumerate(_DISPLAY)}
    part_ids: dict[str, int] = {}
    for part in parts:
        mesh = part.print_pose
        vertices = np.asarray(mesh.vertices, dtype=np.float64)
        faces = np.asarray(mesh.faces, dtype=np.int64)
        vertex_xml = "\n".join(
            f'<vertex x="{x:.5f}" y="{y:.5f}" z="{z:.5f}"/>' for x, y, z in vertices
        )
        face_xml = "\n".join(
            f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in faces
        )
        objects.append(
            f'<object id="{object_id}" type="model" name="{escape(part.name)}" pid="1" pindex="{material_index[part.material]}">'
            f"<mesh><vertices>{vertex_xml}</vertices><triangles>{face_xml}</triangles></mesh></object>"
        )
        part_ids[part.name] = object_id
        object_id += 1
    for name, group in print_groups(parts).items():
        if len(group) == 1:
            group_id = part_ids[group[0].name]
        else:
            group_id = object_id
            components = "".join(f'<component objectid="{part_ids[part.name]}"/>' for part in group)
            objects.append(
                f'<object id="{group_id}" type="model" name="{escape(name)}">'
                f'<components>{components}</components></object>'
            )
            object_id += 1
        items.append(
            f'<item objectid="{group_id}" transform="{_matrix_attribute(transforms[group[0].name])}"/>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<model unit="millimeter" xml:lang="en-US" '
        'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
        'xmlns:m="http://schemas.microsoft.com/3dmanufacturing/material/2015/02" '
        'requiredextensions="m">'
        '<metadata name="Application">OmniTechs Color Bauble</metadata>'
        f'<metadata name="ColorStatus">{escape(color_status)}</metadata>'
        "<resources>"
        f'<m:colorgroup id="1">{colors}</m:colorgroup>'
        f'{"".join(objects)}'
        "</resources>"
        f'<build>{"".join(items)}</build>'
        "</model>"
    )


def _plate_transforms(parts: list[Part]) -> dict[str, np.ndarray] | None:
    transforms = pack_on_bed(parts)
    if any(
        np.any(part.print_pose.bounds[1, :2] + transforms[part.name][:2, 3] > BED_MAX_MM + 1e-8)
        for part in parts
    ):
        return None
    return transforms


def _write_3mf(
    path: str | io.BytesIO,
    parts: list[Part],
    transforms: dict[str, np.ndarray],
    color_status: str,
) -> None:
    model = _model_xml(parts, transforms, color_status)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES)
        archive.writestr("_rels/.rels", _RELS)
        archive.writestr("3D/3dmodel.model", model)


def export_calibration_target(profile: dict) -> bytes:
    meshes, layout = build_calibration_plate(profile)
    parts = [
        Part(name=channel, role="calibration", material=channel, assembly=mesh,
             print_pose=mesh, print_group="calibration-target")
        for channel, mesh in meshes.items()
    ]
    transforms = _plate_transforms(parts)
    if transforms is None:
        raise ValueError("The calibration target does not fit the P1S print bed.")
    model = io.BytesIO()
    _write_3mf(model, parts, transforms, "Unmeasured calibration target")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("calibration-profile.json", save_profile(profile))
        archive.writestr("plate-layout.json", json.dumps(layout, indent=2))
        archive.writestr("calibration-target.3mf", model.getvalue())
        for channel, mesh in meshes.items():
            archive.writestr(f"{channel}.stl", _stl_bytes(mesh))
    return buffer.getvalue()


def export_zip(result: OrnamentResult) -> bytes:
    combined = _plate_transforms(result.parts)
    plate_groups = (
        {"bauble-print.3mf": result.parts}
        if combined is not None
        else {f"plates/{name}.3mf": parts for name, parts in print_groups(result.parts).items()}
    )
    layouts: dict[str, dict[str, np.ndarray]] = {}
    part_plates: dict[str, str] = {}
    for filename, parts in plate_groups.items():
        transforms = combined if combined is not None else _plate_transforms(parts)
        if transforms is None:
            raise ValueError("An ornament print group does not fit the P1S print bed.")
        layouts[filename] = transforms
        part_plates.update((part.name, filename) for part in parts)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as package:
        manifest = {
            "format": "color-bauble.export/v1",
            "calibration_label": result.calibration_label,
            "calibrated": result.calibrated,
            "estimate": result.estimate,
            "notes": result.notes,
            "parts": [
                {
                    "name": part.name,
                    "role": part.role,
                    "material": part.material,
                    "print_group": part.print_group,
                    "print_3mf": part_plates[part.name],
                    "assembly_stl": f"assembly/{part.name}.stl",
                    "print_stl": f"print/{part.name}.stl",
                }
                for part in result.parts
            ],
            "slicer": {
                "printer": "Bambu Lab P1S",
                "nozzle_mm": result.estimate["nozzle_mm"],
                "layer_height_mm": result.estimate["layer_height_mm"],
                "first_layer_height_mm": result.estimate["layer_height_mm"],
                "infill": "100% rectilinear",
                "print_3mfs": list(plate_groups),
                "load": (
                    "Use one 3MF per named plate for this diameter."
                    if combined is None else "Import bauble-print.3mf without splitting its objects."
                ),
                "filaments": {key: name for key, (name, _) in _DISPLAY.items()},
                "assign": (
                    "In Bambu Studio's color import dialog, map Cyan, Magenta, Yellow and White "
                    "to your matching filaments. Keep each shell grouped."
                ),
            },
        }
        package.writestr("manifest.json", json.dumps(manifest, indent=2))
        for part in result.parts:
            package.writestr(f"assembly/{part.name}.stl", _stl_bytes(part.assembly))
            posed = part.print_pose.copy()
            posed.apply_transform(layouts[part_plates[part.name]][part.name])
            package.writestr(f"print/{part.name}.stl", _stl_bytes(posed))
        for filename, parts in plate_groups.items():
            plate = io.BytesIO()
            _write_3mf(plate, parts, layouts[filename], result.calibration_label)
            package.writestr(filename, plate.getvalue())
    return buffer.getvalue()


def write_3mf(path: str, result: OrnamentResult) -> None:
    transforms = _plate_transforms(result.parts)
    if transforms is None:
        raise ValueError("The ornament needs multiple P1S plates. Export a ZIP instead.")
    _write_3mf(path, result.parts, transforms, result.calibration_label)
