import io
import json
import zipfile
from xml.etree import ElementTree

import numpy as np
import pytest
import trimesh

from color_bauble.exporting import export_zip, write_3mf
from color_bauble.ornament import (
    BED_MAX_MM,
    P1S_EXCLUDED_CORNER_DEPTH_MM,
    P1S_EXCLUDED_CORNER_WIDTH_MM,
    OrnamentRequest,
    _shell_fields,
    build_ornament,
    pack_on_bed,
    print_groups,
)
from color_bauble.patterns import solid


def _tiny_request(**overrides) -> OrnamentRequest:
    data = dict(
        diameter_mm=90,
        nozzle_mm=0.2,
        layer_height_mm=0.2,
        min_shell_mm=0.8,
        max_shell_mm=1.6,
        match_mode="fast",
        grid_n=22,
        text="CHRISTMAS 2026",
    )
    data.update(overrides)
    return OrnamentRequest(**data)


@pytest.mark.parametrize(
    ("recipe", "outer_layers", "rear_layers"),
    [((0, 4, 3, 3), 1, 2), ((0, 0, 0, 10), 10, 0)],
)
def test_shell_uses_the_white_layers_that_the_color_solver_counted(recipe, outer_layers, rear_layers):
    fields = _shell_fields(
        np.tile(recipe, (2, 2, 1)),
        request=_tiny_request(),
        radius=45,
        n_theta=4,
        n_phi=8,
        layer_height=0.1,
        min_layers=8,
        skin_layers=1,
        hemisphere="top",
        theta_min=0.15,
    )
    np.testing.assert_allclose(fields["outer_white"], outer_layers * 0.1)
    np.testing.assert_allclose(fields["rear_white"], rear_layers * 0.1)
    total = fields["C"] + fields["M"] + fields["Y"] + fields["outer_white"] + fields["rear_white"]
    np.testing.assert_allclose(total, sum(recipe) * 0.1)


def test_shell_rejects_recipes_without_the_required_white_skin():
    with pytest.raises(ValueError, match="required white exterior"):
        _shell_fields(
            np.tile((4, 3, 3, 0), (2, 2, 1)),
            request=_tiny_request(),
            radius=45,
            n_theta=4,
            n_phi=8,
            layer_height=0.1,
            min_layers=8,
            skin_layers=1,
            hemisphere="top",
            theta_min=0.15,
        )


def test_red_sphere_export_is_a_curved_shell():
    result = build_ornament(solid((220, 32, 40), 48), _tiny_request())
    assert result.calibrated is False
    assert "UNCALIBRATED" in result.calibration_label
    assert result.estimate["shape"] == "spherical-lithophane"
    names = {part.name for part in result.parts}
    assert {"lock-ring", "top-W", "top-M", "top-Y", "bottom-W", "bottom-M", "bottom-Y"} <= names
    assert "nameplate" not in names
    by_name = {part.name: part for part in result.parts}
    for name in ("top-M", "top-Y", "top-W", "bottom-W", "bottom-M"):
        mesh = by_name[name].assembly
        assert mesh.is_watertight, name
    # The hanger is the top of the upper shell, past the sphere.
    assert by_name["top-W"].assembly.bounds[1, 1] > 48
    package = zipfile.ZipFile(io.BytesIO(export_zip(result)))
    assert "bauble-print.3mf" in package.namelist()
    manifest = json.loads(package.read("manifest.json"))
    assert manifest["calibrated"] is False
    inner = zipfile.ZipFile(io.BytesIO(package.read("bauble-print.3mf")))
    model = inner.read("3D/3dmodel.model").decode("utf-8")
    assert "top-M" in model
    assert 'unit="millimeter"' in model

    namespace = {
        "m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02",
        "materials": "http://schemas.microsoft.com/3dmanufacturing/material/2015/02",
    }
    root = ElementTree.fromstring(model)
    palette = root.find("m:resources/materials:colorgroup", namespace)
    assert palette is not None
    colors = [item.attrib["color"] for item in palette.findall("materials:color", namespace)]
    assert dict(zip(("C", "M", "Y", "W"), colors, strict=True)) == {
        "C": "#00AEEF", "M": "#EC008C", "Y": "#F4EE2A", "W": "#F4F1EA",
    }
    objects = {obj.attrib["id"]: obj for obj in root.findall("m:resources/m:object", namespace)}
    for obj in objects.values():
        if obj.find("m:mesh", namespace) is not None:
            part = by_name[obj.attrib["name"]]
            assert obj.attrib["pid"] == palette.attrib["id"]
            assert int(obj.attrib["pindex"]) == ("C", "M", "Y", "W").index(part.material)
    build = [objects[item.attrib["objectid"]] for item in root.findall("m:build/m:item", namespace)]
    assert [obj.attrib["name"] for obj in build] == ["top", "bottom", "lock-ring"]
    for shell in build[:2]:
        components = shell.findall("m:components/m:component", namespace)
        names = {objects[component.attrib["objectid"]].attrib["name"] for component in components}
        assert {f"{shell.attrib['name']}-{material}" for material in ("M", "Y", "W")} <= names

    transforms = pack_on_bed(result.parts)
    groups = print_groups(result.parts)
    for name, side in (("top", 1), ("bottom", -1)):
        shell = groups[name]
        reference = transforms[shell[0].name]
        bed_lift = shell[0].print_pose.vertices[0, 2] - side * shell[0].assembly.vertices[0, 1]
        for part in shell:
            np.testing.assert_allclose(transforms[part.name], reference)
            minimum = part.print_pose.bounds[0, :2] + reference[:2, 3]
            assert minimum[0] > P1S_EXCLUDED_CORNER_WIDTH_MM or minimum[1] > P1S_EXCLUDED_CORNER_DEPTH_MM
            np.testing.assert_allclose(
                part.print_pose.vertices[:, 2] - side * part.assembly.vertices[:, 1],
                bed_lift,
                atol=1e-8,
            )
    assert not np.array_equal(transforms[groups["top"][0].name], transforms[groups["bottom"][0].name])


def test_large_ornament_exports_only_usable_plates(tmp_path):
    result = build_ornament(solid((220, 32, 40), 48), _tiny_request(diameter_mm=160))
    standalone = tmp_path / "oversize.3mf"
    with pytest.raises(ValueError, match="multiple P1S plates"):
        write_3mf(str(standalone), result)
    assert not standalone.exists()

    namespace = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
    with zipfile.ZipFile(io.BytesIO(export_zip(result))) as package:
        manifest = json.loads(package.read("manifest.json"))
        plate_files = manifest["slicer"]["print_3mfs"]
        assert plate_files == ["plates/top.3mf", "plates/bottom.3mf", "plates/lock-ring.3mf"]
        assert sorted(item for item in package.namelist() if item.endswith(".3mf")) == sorted(plate_files)
        for filename in plate_files:
            members = [part for part in manifest["parts"] if part["print_3mf"] == filename]
            assert members
            with zipfile.ZipFile(io.BytesIO(package.read(filename))) as plate:
                model = ElementTree.fromstring(plate.read("3D/3dmodel.model"))
            items = model.findall("m:build/m:item", namespace)
            assert len(items) == 1
            translation = np.array([float(value) for value in items[0].attrib["transform"].split()][9:11])
            vertices = model.findall(".//m:vertex", namespace)
            xy = np.array([[float(vertex.attrib[key]) for key in ("x", "y")] for vertex in vertices])
            assert np.min(xy + translation) >= 1.0 - 1e-5
            assert np.max(xy + translation) <= BED_MAX_MM + 1e-5
            for part in members:
                mesh = trimesh.load_mesh(io.BytesIO(package.read(part["print_stl"])), file_type="stl")
                assert np.min(mesh.bounds[0, :2]) >= 1.0 - 1e-5
                assert np.max(mesh.bounds[1, :2]) <= BED_MAX_MM + 1e-5
                x, y = mesh.bounds[0, :2]
                assert x > P1S_EXCLUDED_CORNER_WIDTH_MM or y > P1S_EXCLUDED_CORNER_DEPTH_MM


def test_clearance_is_recorded_on_the_same_size_shell():
    loose = build_ornament(solid((40, 180, 70)), _tiny_request(clearance_mm=0.45))
    tight = build_ornament(solid((40, 180, 70)), _tiny_request(clearance_mm=0.15))
    assert loose.estimate["shell_radius_mm"] == tight.estimate["shell_radius_mm"]
    assert loose.estimate["clearance_mm"] > tight.estimate["clearance_mm"]
