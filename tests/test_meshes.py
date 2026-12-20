import numpy as np

from color_bauble.meshes import hemisphere_channel_mesh, hemisphere_mesh, lock_ring_mesh, voxel_mesh


def test_solid_voxel_slab_is_watertight_and_has_the_right_volume():
    occupied = np.ones((8, 5, 4), dtype=bool)
    mesh = voxel_mesh(occupied, pitch_xy=1.0, pitch_z=0.5)
    assert mesh.is_watertight
    assert mesh.is_winding_consistent
    assert abs(mesh.volume - (8 * 5 * 4 * 0.5)) < 1e-6


def test_voxel_hole_stays_watertight():
    occupied = np.ones((9, 9, 3), dtype=bool)
    occupied[3:6, 3:6, :] = False
    mesh = voxel_mesh(occupied, 1.0, 1.0)
    assert mesh.is_watertight
    assert mesh.volume == (9 * 9 * 3) - (3 * 3 * 3)


def test_back_hemisphere_is_a_closed_shell():
    mesh = hemisphere_mesh(
        outer_radius=45,
        wall=2.2,
        flange_width=2.4,
        flange_height=2.0,
        window=False,
        n_theta=24,
        n_phi=36,
    )
    assert mesh.is_watertight
    assert mesh.volume > 1000


def test_front_hemisphere_window_is_closed_and_open_through_the_seat():
    mesh = hemisphere_mesh(
        outer_radius=45,
        wall=2.3,
        flange_width=2.4,
        flange_height=2.0,
        window=True,
        counterbore_radius=18,
        through_radius=16.2,
        insert_thickness=1.6,
        recess=0.35,
        lip_mm=0.4,
        n_theta=28,
        n_phi=40,
    )
    assert mesh.is_watertight
    assert mesh.volume > 1000
    # The flange bottom sits on the bed and the pole is the high point.
    assert mesh.bounds[0, 2] > -1e-6
    assert mesh.bounds[1, 2] > 40


def test_hanging_cap_is_part_of_the_shell():
    n_theta, n_phi = 10, 16
    outer = np.full((n_theta, n_phi), 45.0)
    inner = np.full((n_theta, n_phi), 43.6)
    mesh = hemisphere_channel_mesh(
        inner,
        outer,
        theta_min=0.32,
        theta_max=np.pi / 2,
        center_z=0.0,
        flange_width=2.2,
        flange_drop=2.0,
        cap=True,
    )
    assert mesh.is_watertight
    assert mesh.bounds[1, 2] > 45


def test_photo_shell_is_a_closed_hemisphere():
    n_theta, n_phi = 10, 18
    outer = np.full((n_theta, n_phi), 45.0)
    inner = np.full((n_theta, n_phi), 43.4)
    mesh = hemisphere_channel_mesh(inner, outer, theta_max=np.pi / 2, center_z=2.0, flange_width=2.4, flange_drop=2.0)
    assert mesh.is_watertight
    assert mesh.bounds[0, 2] == 0 or mesh.bounds[0, 2] > -1e-6
    assert mesh.bounds[1, 2] > 40


def test_sparse_photo_channels_close_borders_without_joining_diagonal_cells():
    outer = np.full((3, 8), 45.0)
    inner = outer.copy()
    inner[:2, :2] -= 1.2
    inner[1:, 1:3] -= 1.2

    mesh = hemisphere_channel_mesh(
        inner,
        outer,
        theta_min=0.25,
        theta_max=np.pi / 2,
        flange_width=2.4,
        flange_drop=2.0,
    )

    assert mesh.is_watertight
    assert mesh.is_winding_consistent
    assert mesh.body_count == 2


def test_disjoint_slices_of_a_pole_keep_separate_radial_edges():
    outer = np.full((3, 8), 45.0)
    inner = outer.copy()
    inner[0] -= 1.2
    inner[1:, [0, 1, 4, 5]] -= 1.2

    mesh = hemisphere_channel_mesh(inner, outer, theta_max=np.pi / 2)

    assert mesh.is_watertight
    assert mesh.is_winding_consistent
    assert mesh.body_count == 2


def test_lock_ring_is_watertight():
    mesh = lock_ring_mesh(flange_outer_radius=47.4, flange_height=2.0, clearance=0.25, n_phi=48)
    assert mesh.is_watertight
    assert mesh.is_winding_consistent
    assert mesh.volume > 0
