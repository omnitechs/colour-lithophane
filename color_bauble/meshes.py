"""Manifold mesh builders.

The ornament shell is a hemisphere whose wall thickness carries the photograph.
Each CMYW channel is its own closed radial shell. Calibration patches remain
flat voxel stacks because a calibration plate has to be photographed.
"""

from __future__ import annotations

import numpy as np
import trimesh

from color_bauble.caps import DEFAULT_CAP, require_cap


def _signed_volume(vertices: np.ndarray, faces: np.ndarray) -> float:
    triangles = vertices[faces]
    return float(np.einsum("ij,ij->i", triangles[:, 0], np.cross(triangles[:, 1], triangles[:, 2])).sum() / 6.0)


def _mesh(vertices: np.ndarray, faces: np.ndarray) -> trimesh.Trimesh:
    if len(faces) == 0:
        raise ValueError("Mesh builder produced no faces.")
    faces = np.asarray(faces, dtype=np.int64)
    vertices = np.asarray(vertices, dtype=np.float64)
    if _signed_volume(vertices, faces) < 0:
        faces = faces[:, ::-1]
    mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
    mesh.update_faces(mesh.nondegenerate_faces())
    mesh.remove_unreferenced_vertices()
    return mesh


def voxel_mesh(occupied: np.ndarray, pitch_xy: float, pitch_z: float, origin: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> trimesh.Trimesh:
    """Closed mesh of a boolean voxel grid shaped (nx, ny, nz).

    Voxel (i, j, k) occupies x in [origin+i*pitch, ...+pitch], and the same
    for y and z. Faces between two occupied voxels are omitted.
    """

    solid = np.asarray(occupied, dtype=bool)
    if solid.ndim != 3:
        raise ValueError("occupied must be (nx, ny, nz).")
    nx, ny, nz = solid.shape
    if not solid.any():
        raise ValueError("Cannot mesh an empty material.")
    ox, oy, oz = origin
    # Pad so neighbor checks at the border see empty space.
    padded = np.pad(solid, 1, constant_values=False)
    faces: list[tuple[int, int, int]] = []
    used: dict[tuple[int, int, int], int] = {}
    vertices: list[tuple[float, float, float]] = []

    def vertex(ix: int, iy: int, iz: int) -> int:
        key = (ix, iy, iz)
        found = used.get(key)
        if found is not None:
            return found
        index = len(vertices)
        used[key] = index
        vertices.append((ox + ix * pitch_xy, oy + iy * pitch_xy, oz + iz * pitch_z))
        return index

    def quad(a, b, c, d) -> None:
        faces.append((a, b, c))
        faces.append((a, c, d))

    # Iterate occupied cells in the unpadded grid. Padded index is +1.
    xs, ys, zs = np.nonzero(solid)
    for i, j, k in zip(xs.tolist(), ys.tolist(), zs.tolist(), strict=True):
        pi, pj, pk = i + 1, j + 1, k + 1
        if not padded[pi, pj, pk + 1]:
            quad(vertex(i, j, k + 1), vertex(i + 1, j, k + 1), vertex(i + 1, j + 1, k + 1), vertex(i, j + 1, k + 1))
        if not padded[pi, pj, pk - 1]:
            quad(vertex(i, j, k), vertex(i, j + 1, k), vertex(i + 1, j + 1, k), vertex(i + 1, j, k))
        if not padded[pi + 1, pj, pk]:
            quad(vertex(i + 1, j, k), vertex(i + 1, j + 1, k), vertex(i + 1, j + 1, k + 1), vertex(i + 1, j, k + 1))
        if not padded[pi - 1, pj, pk]:
            quad(vertex(i, j, k), vertex(i, j, k + 1), vertex(i, j + 1, k + 1), vertex(i, j + 1, k))
        if not padded[pi, pj + 1, pk]:
            quad(vertex(i, j + 1, k), vertex(i, j + 1, k + 1), vertex(i + 1, j + 1, k + 1), vertex(i + 1, j + 1, k))
        if not padded[pi, pj - 1, pk]:
            quad(vertex(i, j, k), vertex(i + 1, j, k), vertex(i + 1, j, k + 1), vertex(i, j, k + 1))
    return _mesh(np.asarray(vertices, dtype=np.float64), np.asarray(faces, dtype=np.int64))


def _ear_triangulate(polygon: np.ndarray) -> list[tuple[int, int, int]]:
    """Ear-clip a simple polygon. `polygon` is (n, 2), CCW or CW."""

    points = [tuple(map(float, row)) for row in polygon]
    count = len(points)
    if count < 3:
        return []
    area = 0.0
    for i, point in enumerate(points):
        nxt = points[(i + 1) % count]
        area += point[0] * nxt[1] - nxt[0] * point[1]
    indices = list(range(count))
    if area < 0:
        indices.reverse()
    triangles: list[tuple[int, int, int]] = []

    def convex(i0: int, i1: int, i2: int) -> bool:
        ax, ay = points[i0]
        bx, by = points[i1]
        cx, cy = points[i2]
        return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) > 1e-12

    def inside(p: int, i0: int, i1: int, i2: int) -> bool:
        ax, ay = points[i0]
        bx, by = points[i1]
        cx, cy = points[i2]
        px, py = points[p]

        def sign(x1, y1, x2, y2, x3, y3):
            return (x1 - x3) * (y2 - y3) - (x2 - x3) * (y1 - y3)

        d1 = sign(px, py, ax, ay, bx, by)
        d2 = sign(px, py, bx, by, cx, cy)
        d3 = sign(px, py, cx, cy, ax, ay)
        has_neg = d1 < -1e-12 or d2 < -1e-12 or d3 < -1e-12
        has_pos = d1 > 1e-12 or d2 > 1e-12 or d3 > 1e-12
        return not (has_neg and has_pos)

    guard = 0
    while len(indices) > 3 and guard < count * count:
        guard += 1
        clipped = False
        for position in range(len(indices)):
            i0 = indices[(position - 1) % len(indices)]
            i1 = indices[position]
            i2 = indices[(position + 1) % len(indices)]
            if not convex(i0, i1, i2):
                continue
            if any(inside(other, i0, i1, i2) for other in indices if other not in (i0, i1, i2)):
                continue
            triangles.append((i0, i1, i2))
            del indices[position]
            clipped = True
            break
        if not clipped:
            break
    if len(indices) == 3:
        triangles.append((indices[0], indices[1], indices[2]))
    return triangles


def revolve_profile(
    profile: np.ndarray,
    *,
    n_phi: int,
    phi0: float = 0.0,
    phi1: float = 2.0 * np.pi,
    cap_ends: bool = False,
) -> trimesh.Trimesh:
    """Revolve a closed (rho, z) profile around Z.

    Points with rho near 0 collapse to a single pole vertex. A partial sweep
    sets `cap_ends` so the start and end planes close the solid.
    """

    ring = np.asarray(profile, dtype=np.float64)
    if np.linalg.norm(ring[0] - ring[-1]) > 1e-9:
        ring = np.vstack([ring, ring[0]])
    n = len(ring) - 1
    phi = np.linspace(phi0, phi1, n_phi, endpoint=cap_ends is False and np.isclose((phi1 - phi0) % (2 * np.pi), 0.0))
    full_turn = (not cap_ends) and np.isclose((phi1 - phi0) % (2.0 * np.pi), 0.0)
    if full_turn:
        phi = np.linspace(phi0, phi1, n_phi, endpoint=False)
    else:
        phi = np.linspace(phi0, phi1, n_phi, endpoint=True)
    vertices: list[tuple[float, float, float]] = []
    index_of: dict[tuple[int, int], int] = {}

    def add(point_index: int, phi_index: int) -> int:
        key = (point_index, -1 if ring[point_index, 0] <= 1e-8 else phi_index)
        found = index_of.get(key)
        if found is not None:
            return found
        rho, z = ring[point_index]
        angle = float(phi[phi_index])
        index = len(vertices)
        index_of[key] = index
        vertices.append((float(rho * np.cos(angle)), float(rho * np.sin(angle)), float(z)))
        return index

    faces: list[tuple[int, int, int]] = []
    phi_count = len(phi)
    span = phi_count if full_turn else phi_count - 1
    for p in range(span):
        nxt = (p + 1) % phi_count
        for i in range(n):
            j = (i + 1) % n
            r0 = ring[i, 0] > 1e-8
            r1 = ring[j, 0] > 1e-8
            a = add(i, p)
            b = add(j, p)
            c = add(j, nxt)
            d = add(i, nxt)
            if r0 and r1:
                faces.append((a, d, c))
                faces.append((a, c, b))
            elif r0 and not r1:
                faces.append((a, d, b))
            elif r1 and not r0:
                faces.append((a, c, b))
    if cap_ends:
        polygon = ring[:-1, :2]
        # Triangulate in (rho, z). Map onto each end plane.
        triangles = _ear_triangulate(polygon)
        # Match the profile order first. The starting rim opposes that order,
        # and the ending rim follows it.
        area = 0.0
        for i in range(len(polygon)):
            nxt = polygon[(i + 1) % len(polygon)]
            area += polygon[i, 0] * nxt[1] - nxt[0] * polygon[i, 1]
        if area < 0:
            triangles = [(a, c, b) for a, b, c in triangles]
        for end, sign in ((0, 1), (phi_count - 1, -1)):
            for a, b, c in triangles:
                ia, ib, ic = add(a, end), add(b, end), add(c, end)
                if sign > 0:
                    faces.append((ia, ib, ic))
                else:
                    faces.append((ia, ic, ib))
    return _mesh(np.asarray(vertices, dtype=np.float64), np.asarray(faces, dtype=np.int64))


def _arc(radius: float, center_z: float, theta0: float, theta1: float, count: int) -> np.ndarray:
    theta = np.linspace(theta0, theta1, count)
    rho = radius * np.sin(theta)
    z = center_z + radius * np.cos(theta)
    return np.column_stack([rho, z])


def hemisphere_mesh(
    *,
    outer_radius: float,
    wall: float,
    flange_width: float,
    flange_height: float,
    window: bool,
    counterbore_radius: float = 0.0,
    through_radius: float = 0.0,
    insert_thickness: float = 0.0,
    recess: float = 0.3,
    lip_mm: float = 0.0,
    n_theta: int = 48,
    n_phi: int = 72,
) -> trimesh.Trimesh:
    """Hollow hemisphere, rim flange on the bed, pole up.

    The local equator of the sphere sits at z = flange_height. The flange
    occupies z = 0..flange_height and extends outside the sphere so a lock
    ring can capture it. A front window is a counterbored through-hole.
    """

    if wall <= 0 or outer_radius <= wall + 1:
        raise ValueError("Hemisphere wall must leave a hollow interior.")
    inner_radius = outer_radius - wall
    center_z = flange_height
    flange_outer = outer_radius + flange_width
    if window:
        if not (0 < through_radius < counterbore_radius < outer_radius * 0.92):
            raise ValueError("Window radii must sit inside the hemisphere.")
        profile = _window_profile(
            outer_radius=outer_radius,
            inner_radius=inner_radius,
            center_z=center_z,
            flange_outer=flange_outer,
            counterbore_radius=counterbore_radius,
            through_radius=through_radius,
            insert_thickness=insert_thickness,
            recess=recess,
            lip_mm=lip_mm,
            n_theta=n_theta,
        )
        return revolve_profile(profile, n_phi=n_phi)
    outer = _arc(outer_radius, center_z, 0.0, np.pi / 2, n_theta)
    inner = _arc(inner_radius, center_z, np.pi / 2, 0.0, n_theta)
    profile_points = [tuple(point) for point in outer]
    profile_points.append((flange_outer, center_z))
    profile_points.append((flange_outer, 0.0))
    profile_points.append((inner_radius, 0.0))
    profile_points.extend((float(rho), float(z)) for rho, z in inner[1:])
    return revolve_profile(np.asarray(profile_points, dtype=np.float64), n_phi=n_phi)


def _window_profile(
    *,
    outer_radius: float,
    inner_radius: float,
    center_z: float,
    flange_outer: float,
    counterbore_radius: float,
    through_radius: float,
    insert_thickness: float,
    recess: float,
    lip_mm: float,
    n_theta: int,
) -> np.ndarray:
    z_outer = center_z + float(np.sqrt(outer_radius**2 - counterbore_radius**2))
    z_top = z_outer - recess
    z_floor = z_top - insert_thickness
    z_inner_through = center_z + float(np.sqrt(max(inner_radius**2 - through_radius**2, 0.0)))
    lip = min(lip_mm, max(counterbore_radius - through_radius - 0.2, 0.0))
    if z_floor <= center_z + 1.0:
        raise ValueError("Insert seat collides with the rim. Use a smaller window or a thinner stack.")
    points: list[tuple[float, float]] = []
    outer = _arc(outer_radius, center_z, np.arcsin(counterbore_radius / outer_radius), np.pi / 2, n_theta)
    points.extend((float(rho), float(z)) for rho, z in outer)
    points.append((flange_outer, center_z))
    points.append((flange_outer, 0.0))
    points.append((inner_radius, 0.0))
    points.append((inner_radius, center_z))
    inner = _arc(
        inner_radius,
        center_z,
        np.pi / 2,
        np.arcsin(np.clip(through_radius / inner_radius, 0, 1)),
        n_theta,
    )
    points.extend((float(rho), float(z)) for rho, z in inner[1:])
    points.append((through_radius, z_floor))
    points.append((counterbore_radius, z_floor))
    points.append((counterbore_radius, z_top))
    if lip > 0.05:
        points.append((counterbore_radius - lip, z_top))
        points.append((counterbore_radius - lip, z_outer))
    # Drop consecutive duplicates so the revolved quads are not zero-area.
    cleaned = [points[0]]
    for point in points[1:]:
        if abs(point[0] - cleaned[-1][0]) > 1e-6 or abs(point[1] - cleaned[-1][1]) > 1e-6:
            cleaned.append(point)
    return np.asarray(cleaned, dtype=np.float64)


def lock_ring_mesh(
    *,
    flange_outer_radius: float,
    flange_height: float,
    clearance: float,
    n_phi: int = 96,
) -> trimesh.Trimesh:
    """Split ring that hooks both rim flanges. The gap lets it flex open."""

    half_channel = flange_height + clearance / 2.0
    lip = 1.0
    z_out = half_channel + lip
    rho_hook = flange_outer_radius - 1.5
    rho_seat = flange_outer_radius + clearance
    rho_back = rho_seat + 1.8
    profile = np.array(
        [
            (rho_hook, z_out),
            (rho_back, z_out),
            (rho_back, -z_out),
            (rho_hook, -z_out),
            (rho_hook, -half_channel),
            (rho_seat, -half_channel),
            (rho_seat, half_channel),
            (rho_hook, half_channel),
        ],
        dtype=np.float64,
    )
    gap = np.deg2rad(28.0)
    return revolve_profile(profile, n_phi=n_phi, phi0=gap / 2.0, phi1=2.0 * np.pi - gap / 2.0, cap_ends=True)


def stack_occupancy(
    skin: np.ndarray,
    cyan: np.ndarray,
    magenta: np.ndarray,
    yellow: np.ndarray,
    rear_white: np.ndarray,
    *,
    rim: np.ndarray,
    seat_layers: int,
) -> dict[str, np.ndarray]:
    """Build per-material voxel grids.

    Print order from the bed (viewer side) upward (LED side):
    white skin, cyan, magenta, yellow, rear white. The rim is solid white
    for the full seat so the medallion has a frame and a flat mounting edge.
    """

    nx, ny = cyan.shape
    grids = {name: np.zeros((nx, ny, seat_layers), dtype=bool) for name in ("C", "M", "Y", "W")}
    for ix in range(nx):
        for iy in range(ny):
            if rim[ix, iy]:
                grids["W"][ix, iy, :seat_layers] = True
                continue
            if skin[ix, iy] <= 0 and cyan[ix, iy] <= 0 and magenta[ix, iy] <= 0 and yellow[ix, iy] <= 0 and rear_white[ix, iy] <= 0:
                continue
            z = 0
            steps = (
                ("W", int(skin[ix, iy])),
                ("C", int(cyan[ix, iy])),
                ("M", int(magenta[ix, iy])),
                ("Y", int(yellow[ix, iy])),
                ("W", int(rear_white[ix, iy])),
            )
            for name, count in steps:
                count = max(0, min(count, seat_layers - z))
                if count:
                    grids[name][ix, iy, z : z + count] = True
                    z += count
    return grids


def seal_voxel_diagonals(solid: np.ndarray) -> np.ndarray:
    """Fill cells so occupied voxels share faces instead of only a corner.

    A one-pixel ring around a circle otherwise meets on the diagonal. Two
    boxes that touch only on an edge are not a manifold solid.
    """

    sealed = np.asarray(solid, dtype=bool).copy()
    nx, ny, nz = sealed.shape
    for _ in range(4):
        changed = False
        for k in range(nz):
            for i in range(nx - 1):
                for j in range(ny - 1):
                    block = sealed[i : i + 2, j : j + 2, k]
                    if int(block.sum()) != 2:
                        continue
                    main = bool(block[0, 0]) and bool(block[1, 1]) and not block[0, 1] and not block[1, 0]
                    anti = bool(block[0, 1]) and bool(block[1, 0]) and not block[0, 0] and not block[1, 1]
                    if not main and not anti:
                        continue
                    if main:
                        sealed[i, j + 1, k] = True
                    else:
                        sealed[i, j, k] = True
                    changed = True
        if not changed:
            break
    return sealed


def _attach_hanging_cap(
    vertices: list[tuple[float, float, float]],
    faces: list[tuple[int, int, int]],
    shell_vertex,
    *,
    n_phi: int,
    phi: np.ndarray,
    theta0: float,
    r_out: np.ndarray,
    r_in: np.ndarray,
    center_z: float,
) -> None:
    """Neck, tab, and vertical ribbon hole joined to the open pole ring."""

    def quad(a: int, b: int, c: int, d: int) -> None:
        faces.append((a, b, c))
        faces.append((a, c, d))

    z_top = center_z + float(np.max(r_out[0])) + 5.0
    z_tab = z_top + 3.2
    hole = 3.0
    rings: dict[tuple[int, str], int] = {}

    def ring(j: int, kind: str) -> int:
        key = (j % n_phi, kind)
        found = rings.get(key)
        if found is not None:
            return found
        angle = float(phi[j % n_phi])
        outer_rho = float(r_out[0, j % n_phi]) * np.sin(theta0)
        inner_rho = float(r_in[0, j % n_phi]) * np.sin(theta0)
        if kind == "neck_out":
            rho, z = outer_rho, z_top
        elif kind == "tab_out":
            rho, z = outer_rho + 3.5, z_top
        elif kind == "tab_top":
            rho, z = outer_rho + 3.5, z_tab
        elif kind == "hole_top":
            rho, z = hole, z_tab
        elif kind == "hole_bot":
            rho, z = hole, z_top
        else:
            rho, z = max(inner_rho, hole + 1.2), z_top
        vertices.append((rho * np.cos(angle), rho * np.sin(angle), z))
        rings[key] = len(vertices) - 1
        return rings[key]

    for j in range(n_phi):
        j2 = (j + 1) % n_phi
        outer_a = shell_vertex(0, j, 1)
        outer_b = shell_vertex(0, j2, 1)
        inner_a = shell_vertex(0, j, 0)
        inner_b = shell_vertex(0, j2, 0)
        neck_a, neck_b = ring(j, "neck_out"), ring(j2, "neck_out")
        tab_a, tab_b = ring(j, "tab_out"), ring(j2, "tab_out")
        top_a, top_b = ring(j, "tab_top"), ring(j2, "tab_top")
        hole_top_a, hole_top_b = ring(j, "hole_top"), ring(j2, "hole_top")
        hole_bot_a, hole_bot_b = ring(j, "hole_bot"), ring(j2, "hole_bot")
        throat_a, throat_b = ring(j, "throat"), ring(j2, "throat")
        quad(outer_a, neck_a, neck_b, outer_b)
        quad(neck_a, tab_a, tab_b, neck_b)
        quad(tab_a, top_a, top_b, tab_b)
        quad(top_a, hole_top_a, hole_top_b, top_b)
        quad(hole_top_a, hole_bot_a, hole_bot_b, hole_top_b)
        quad(hole_bot_a, throat_a, throat_b, hole_bot_b)
        quad(throat_a, inner_a, inner_b, throat_b)


def _attach_lamp_cap(
    vertices: list[tuple[float, float, float]],
    faces: list[tuple[int, int, int]],
    shell_vertex,
    *,
    n_phi: int,
    phi: np.ndarray,
    theta0: float,
    r_out: np.ndarray,
    r_in: np.ndarray,
    center_z: float,
    passage_radius: float,
    seat_radius: float,
    seat_depth: float,
) -> None:
    """Neck with an axial bore. The lamp enters from the top and the socket stops on the shoulder."""

    def quad(a: int, b: int, c: int, d: int) -> None:
        faces.append((a, b, c))
        faces.append((a, c, d))

    z_outer = center_z + float(np.max(r_out[0])) * float(np.cos(theta0))
    z_inner = center_z + float(np.min(r_in[0])) * float(np.cos(theta0))
    z_mouth = z_outer + float(seat_depth) + 1.6
    z_shoulder = z_mouth - float(seat_depth)
    stepped = seat_radius > passage_radius + 0.05
    rings: dict[tuple[int, str], int] = {}

    def ring(j: int, kind: str) -> int:
        key = (j % n_phi, kind)
        found = rings.get(key)
        if found is not None:
            return found
        angle = float(phi[j % n_phi])
        outer_rho = float(r_out[0, j % n_phi]) * np.sin(theta0)
        if kind == "neck_out":
            rho, z = max(outer_rho, seat_radius + 2.0), z_mouth
        elif kind == "mouth":
            rho, z = seat_radius, z_mouth
        elif kind == "seat_bottom":
            rho, z = seat_radius, z_shoulder
        elif kind == "passage_top":
            rho, z = passage_radius, z_shoulder
        else:
            rho, z = passage_radius, z_inner
        vertices.append((rho * np.cos(angle), rho * np.sin(angle), z))
        rings[key] = len(vertices) - 1
        return rings[key]

    for j in range(n_phi):
        j2 = (j + 1) % n_phi
        outer_a = shell_vertex(0, j, 1)
        outer_b = shell_vertex(0, j2, 1)
        inner_a = shell_vertex(0, j, 0)
        inner_b = shell_vertex(0, j2, 0)
        neck_a, neck_b = ring(j, "neck_out"), ring(j2, "neck_out")
        mouth_a, mouth_b = ring(j, "mouth"), ring(j2, "mouth")
        bot_a, bot_b = ring(j, "passage_bot"), ring(j2, "passage_bot")
        quad(outer_a, neck_a, neck_b, outer_b)
        quad(neck_a, mouth_a, mouth_b, neck_b)
        if stepped:
            seat_a, seat_b = ring(j, "seat_bottom"), ring(j2, "seat_bottom")
            pass_a, pass_b = ring(j, "passage_top"), ring(j2, "passage_top")
            quad(mouth_a, seat_a, seat_b, mouth_b)
            quad(seat_a, pass_a, pass_b, seat_b)
            quad(pass_a, bot_a, bot_b, pass_b)
        else:
            quad(mouth_a, bot_a, bot_b, mouth_b)
        quad(bot_a, inner_a, inner_b, bot_b)


def hemisphere_channel_mesh(
    radius_inner: np.ndarray,
    radius_outer: np.ndarray,
    *,
    theta_max: float,
    theta_min: float = 0.0,
    center_z: float = 0.0,
    min_thickness: float = 0.04,
    flange_width: float = 0.0,
    flange_drop: float = 0.0,
    cap: bool = False,
    cap_id: str | None = None,
) -> trimesh.Trimesh:
    """Closed hemispherical shell from `theta_min` out to `theta_max`.

    `radius_inner` and `radius_outer` are (n_theta, n_phi). Row 0 is the pole
    when `theta_min` is 0. An optional flange drops from the equator rim, and
    `cap` grows the selected tree-light neck, or the ribbon hanger, out of the
    pole so it is the same solid as the shell.
    """

    r_in = np.asarray(radius_inner, dtype=np.float64)
    r_out = np.asarray(radius_outer, dtype=np.float64)
    if r_in.shape != r_out.shape or r_in.ndim != 2:
        raise ValueError("Radius fields must share the shape (n_theta, n_phi).")
    n_theta, n_phi = r_in.shape
    if n_theta < 3 or n_phi < 6:
        raise ValueError("Hemisphere grid is too coarse.")
    theta = np.linspace(float(theta_min), float(theta_max), n_theta)
    phi = np.linspace(0.0, 2.0 * np.pi, n_phi, endpoint=False)
    pole = float(theta[0]) < 1e-5
    thick = r_out - r_in
    if pole:
        # Every meridian meets the same pole vertex.
        thick[0, :] = thick[0, 0]
    present = np.zeros((n_theta - 1, n_phi), dtype=bool)
    for i in range(n_theta - 1):
        for j in range(n_phi):
            j2 = (j + 1) % n_phi
            samples = (thick[i, j], thick[i, j2], thick[i + 1, j], thick[i + 1, j2])
            present[i, j] = min(samples) > min_thickness

    if not present.any():
        raise ValueError("Channel has no printable thickness.")

    use_cap = cap and not pole and bool(present[0].all())
    use_flange = (
        flange_width > 0
        and flange_drop > 0
        and abs(theta_max - np.pi / 2) < 0.08
        and bool(present[-1].all())
    )
    pole_sectors = np.zeros(n_phi, dtype=np.int32)
    if pole and not present[0].all():
        gap = int(np.flatnonzero(~present[0])[0])
        sector = 0
        for offset in range(1, n_phi):
            j = (gap + offset) % n_phi
            if present[0, j]:
                if not present[0, (j - 1) % n_phi]:
                    sector += 1
                pole_sectors[j] = sector

    vertices: list[tuple[float, float, float]] = []
    index: dict[tuple[int, int, int, int], int] = {}

    def vertex(i: int, j: int, outer: int, cell: tuple[int, int] | None = None) -> int:
        j %= n_phi
        sector = 0
        if cell is not None:
            if i == 0 and pole:
                sector = int(pole_sectors[cell[1]])
            elif 0 < i < n_theta - 1:
                previous = (j - 1) % n_phi
                northwest, northeast = present[i - 1, previous], present[i - 1, j]
                southwest, southeast = present[i, previous], present[i, j]
                # Opposite cells have distinct radial edges. Sharing their
                # vertex indices would give one edge four incident faces.
                if northwest == southeast and northeast == southwest and northwest != northeast:
                    sector = 1 if cell[0] == i - 1 else 2
        key = (i, 0 if i == 0 and pole else j, outer, sector)
        found = index.get(key)
        if found is not None:
            return found
        radius = float((r_out if outer else r_in)[i, 0 if (i == 0 and pole) else j % n_phi])
        if i == 0 and pole:
            point = (0.0, 0.0, center_z + radius)
        else:
            angle = float(phi[j % n_phi])
            th = float(theta[i])
            point = (
                radius * np.sin(th) * np.cos(angle),
                radius * np.sin(th) * np.sin(angle),
                center_z + radius * np.cos(th),
            )
        index[key] = len(vertices)
        vertices.append(point)
        return index[key]

    def quad(a: int, b: int, c: int, d: int) -> None:
        faces.append((a, b, c))
        faces.append((a, c, d))

    def wall(i0: int, j0: int, i1: int, j1: int, cell: tuple[int, int]) -> None:
        quad(
            vertex(i0, j0, 0, cell),
            vertex(i1, j1, 0, cell),
            vertex(i1, j1, 1, cell),
            vertex(i0, j0, 1, cell),
        )

    faces: list[tuple[int, int, int]] = []
    for i in range(n_theta - 1):
        for j in range(n_phi):
            if not present[i, j]:
                continue
            cell = (i, j)
            j2 = (j + 1) % n_phi

            if i == 0 and pole:
                faces.append((
                    vertex(0, j, 1, cell),
                    vertex(1, j2, 1, cell),
                    vertex(1, j, 1, cell),
                ))
                faces.append((
                    vertex(0, j, 0, cell),
                    vertex(1, j, 0, cell),
                    vertex(1, j2, 0, cell),
                ))
            else:
                quad(
                    vertex(i, j, 1, cell), vertex(i, j2, 1, cell),
                    vertex(i + 1, j2, 1, cell), vertex(i + 1, j, 1, cell),
                )
                quad(
                    vertex(i, j, 0, cell), vertex(i + 1, j, 0, cell),
                    vertex(i + 1, j2, 0, cell), vertex(i, j2, 0, cell),
                )

            if not present[i, (j - 1) % n_phi]:
                wall(i + 1, j, i, j, cell)
            if not present[i, j2]:
                wall(i, j2, i + 1, j2, cell)
            at_rim = i + 1 == n_theta - 1
            if (at_rim and not use_flange) or (not at_rim and not present[i + 1, j]):
                wall(i + 1, j2, i + 1, j, cell)
            if (i > 0 and not present[i - 1, j]) or (i == 0 and not pole and not use_cap):
                wall(i, j, i, j2, cell)

    if use_cap:
        profile = require_cap(cap_id or DEFAULT_CAP)
        shared = dict(
            n_phi=n_phi,
            phi=phi,
            theta0=float(theta[0]),
            r_out=r_out,
            r_in=r_in,
            center_z=center_z,
        )
        if profile.kind == "ribbon":
            _attach_hanging_cap(vertices, faces, vertex, **shared)
        else:
            _attach_lamp_cap(
                vertices,
                faces,
                vertex,
                passage_radius=profile.passage_mm / 2.0,
                seat_radius=profile.seat_mm / 2.0,
                seat_depth=profile.seat_depth_mm,
                **shared,
            )

    if use_flange:
        rim_i = n_theta - 1
        flange_index: dict[tuple[int, int], int] = {}

        def flange_vertex(j: int, kind: int) -> int:
            key = (j % n_phi, kind)
            found = flange_index.get(key)
            if found is not None:
                return found
            angle = float(phi[j % n_phi])
            radius = float(r_out[rim_i, j % n_phi]) + flange_width
            z = center_z if kind == 0 else center_z - flange_drop
            vertices.append((radius * np.cos(angle), radius * np.sin(angle), z))
            flange_index[key] = len(vertices) - 1
            return flange_index[key]

        for j in range(n_phi):
            j2 = (j + 1) % n_phi
            a = vertex(rim_i, j, 1)
            b = vertex(rim_i, j2, 1)
            d = flange_vertex(j, 0)
            c = flange_vertex(j2, 0)
            e = flange_vertex(j, 1)
            f = flange_vertex(j2, 1)
            g = vertex(rim_i, j, 0)
            h = vertex(rim_i, j2, 0)
            quad(a, b, c, d)
            quad(d, c, f, e)
            quad(e, f, h, g)

    return _mesh(np.asarray(vertices, dtype=np.float64), np.asarray(faces, dtype=np.int64))


def occupancy_meshes(
    grids: dict[str, np.ndarray],
    *,
    pitch_xy: float,
    pitch_z: float,
    origin: tuple[float, float, float],
) -> dict[str, trimesh.Trimesh]:
    meshes = {}
    for name, grid in grids.items():
        if grid.any():
            meshes[name] = voxel_mesh(seal_voxel_diagonals(grid), pitch_xy, pitch_z, origin)
    return meshes
