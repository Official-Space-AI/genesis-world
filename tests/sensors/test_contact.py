# Modified by SpaceAI (2026): added the tests of the sensors 'DeformableContact' and 'DeformableContactForce'.
import numpy as np
import torch
import pytest

import genesis as gs
import genesis.utils.geom as gu

from ..utils.assertions import assert_allclose, assert_equal


@pytest.mark.required
@pytest.mark.parametrize("n_envs", [0, 2])
def test_gravity_force(free_box, n_envs, show_viewer, tol):
    GRAVITY = -10.0
    BIAS = (0.1, 0.2, 0.3)
    NOISE = 0.01
    DT = 1e-2
    DELAY_STEPS = 2

    scene = gs.Scene(
        sim_options=gs.options.SimOptions(
            dt=DT,
            gravity=(0.0, 0.0, GRAVITY),
        ),
        profiling_options=gs.options.ProfilingOptions(
            show_FPS=False,
        ),
        show_viewer=show_viewer,
    )

    floor = scene.add_entity(
        morph=gs.morphs.Plane(),
    )

    # Add duck (with convex decomposition enabled) to offset geom index vs link index
    scene.add_entity(
        morph=gs.morphs.Mesh(
            file="meshes/duck.obj",
            scale=0.04,
            pos=(0.0, 1.0, 0.2),
            euler=(90, 0, 90),
        ),
    )

    box = scene.add_entity(
        morph=gs.morphs.MJCF(
            file=free_box((0.5, 0.5, 0.5), 1),  # volume = 1 m^3, mass = 1.0 kg
            pos=(0.0, 0.0, 0.55),
            align=False,
            default_armature=0.0,
        ),
        surface=gs.surfaces.Default(
            color=(1.0, 0.0, 0.0, 1.0),
        ),
    )
    box_2 = scene.add_entity(
        morph=gs.morphs.Box(
            size=(0.2, 0.2, 0.2),  # volume = 0.008 m^3
            pos=(1.0, 0.0, 0.4),
        ),
        material=gs.materials.Rigid(
            rho=100.0,  # mass = 0.8 kg
        ),
        surface=gs.surfaces.Default(
            color=(0.0, 1.0, 0.0, 1.0),
        ),
    )
    box_3 = scene.add_entity(
        morph=gs.morphs.Box(
            size=(0.2, 0.2, 0.2),  # volume = 0.008 m^3
            pos=(1.0, 0.0, 0.61),
        ),
        material=gs.materials.Rigid(
            rho=25.0,  # mass = 0.2 kg
        ),
        surface=gs.surfaces.Default(
            color=(0.0, 0.0, 1.0, 1.0),
        ),
    )

    bool_sensor_floor = scene.add_sensor(
        gs.sensors.Contact(
            entity_idx=floor.idx,
        )
    )
    bool_sensor_box_2 = scene.add_sensor(
        gs.sensors.Contact(
            entity_idx=box_2.idx,
        )
    )
    force_sensor = scene.add_sensor(
        gs.sensors.ContactForce(
            entity_idx=box.idx,
        )
    )
    force_sensor_box_2 = scene.add_sensor(
        gs.sensors.ContactForce(
            entity_idx=box_2.idx,
        )
    )
    force_sensor_noisy = scene.add_sensor(
        gs.sensors.ContactForce(
            entity_idx=box.idx,
            min_force=0.01,
            max_force=(10.0, 20.0, -GRAVITY / 2),
            noise=NOISE,
            bias=BIAS,
            random_walk=(NOISE * 0.01, NOISE * 0.02, NOISE * 0.03),
            delay=DT * DELAY_STEPS,
            jitter=0.01,
        )
    )
    # Adding extra sensor sharing same dtype to force discontinuous memory layout for ground truth when batched
    scene.add_sensor(
        gs.sensors.IMU(
            entity_idx=box.idx,
        )
    )

    with pytest.raises(gs.GenesisException, match="requires entity_idx >= 0"):
        scene.add_sensor(gs.sensors.Contact())
    with pytest.raises(gs.GenesisException, match="requires entity_idx >= 0"):
        scene.add_sensor(gs.sensors.ContactForce())
    scene.build(n_envs=n_envs)

    # Move CoM to get unbalanced forces on each contact points
    box_com_offset = (0.3, 0.1, 0.0)
    box.set_links_COM(box_com_offset)

    # Rotate the box make sure the force is correctly computed in local frame
    box_2.set_dofs_position((np.pi / 2, np.pi / 4, np.pi / 2), dofs_idx_local=slice(3, None))

    # Add another cube on top of it make sure the forces are correctly aggregated
    box_3.set_dofs_position((-np.pi / 2, -np.pi / 4, -np.pi / 2), dofs_idx_local=slice(3, None))

    # Note that it is necessary to do a first step, because the initial state right after reset is not valid
    for _ in range(DELAY_STEPS + 1):
        scene.step()

    # Make sure that box CoM is valid
    assert_allclose(box.get_links_pos(ref=gs.link_ref_frame.root_COM)[..., :2], box_com_offset[:2], tol=tol)

    assert not bool_sensor_floor.read().any(), "ContactSensor for floor should not detect any contact yet."
    assert not bool_sensor_box_2.read().any(), "ContactSensor for box_2 should not detect any contact yet."
    assert_allclose(force_sensor_noisy.read_ground_truth(), 0.0, tol=gs.EPS)
    assert_allclose(force_sensor.read(), force_sensor_noisy.read_ground_truth(), tol=gs.EPS)
    assert_allclose(force_sensor_noisy.read(), BIAS, tol=NOISE * 3)

    for _ in range(20):
        scene.step()

    assert bool_sensor_floor.read().all(), "ContactSensor for floor should detect contact with the ground"
    assert not bool_sensor_box_2.read().any(), "ContactSensor for box_2 should not detect any contact yet."
    assert_allclose(force_sensor_noisy.read(), force_sensor_noisy.read(), tol=gs.EPS)

    for _ in range(80):
        scene.step()

    assert bool_sensor_box_2.read().all(), "ContactSensor for box_2 should detect contact with the ground"

    # Moving force back in world frame because box is not perfectly flat on the ground due to CoM offset
    with np.testing.assert_raises(AssertionError):
        assert_allclose(box.get_quat(), 0.0, atol=tol)
    # Unsaturated GT physics check uses force_sensor (no max_force). force_sensor_noisy clamps in _post_process,
    # which applies uniformly to read() and read_ground_truth().
    assert_allclose(
        gu.transform_by_quat(force_sensor.read_ground_truth(), box.get_quat()), (0.0, 0.0, -GRAVITY), tol=tol
    )

    # FIXME: Adding CoM offset on box is disturbing contact force computations on box_2 for some reason...
    assert_allclose(force_sensor_box_2.read_ground_truth(), (-0.8 * GRAVITY, 0.0, 0.0), tol=1e-2)

    assert_allclose(force_sensor_noisy.read()[..., :2], BIAS[:2], tol=NOISE * 3)
    assert_allclose(force_sensor_noisy.read()[..., 2], -GRAVITY / 2, tol=gs.EPS)


@pytest.mark.required
def test_filter_link_idx(show_viewer, tol):
    scene = gs.Scene(
        sim_options=gs.options.SimOptions(
            gravity=(0.0, 0.0, -10.0),
        ),
        profiling_options=gs.options.ProfilingOptions(
            show_FPS=False,
        ),
        show_viewer=show_viewer,
    )
    floor = scene.add_entity(
        morph=gs.morphs.Plane(),
    )
    box_on_floor = scene.add_entity(
        morph=gs.morphs.Box(
            size=(0.2, 0.2, 0.2),
            pos=(0.0, 0.0, 0.1),
        ),
    )
    box = scene.add_entity(
        morph=gs.morphs.Box(
            size=(0.2, 0.2, 0.2),
            pos=(0.0, 0.5, 0.1),
        ),
    )
    sensor = scene.add_sensor(
        gs.sensors.Contact(
            entity_idx=box_on_floor.idx,
        )
    )
    sensor_filtered = scene.add_sensor(
        gs.sensors.Contact(
            entity_idx=box_on_floor.idx,
            filter_link_idx=(floor.link_start,),
        )
    )
    force_sensor = scene.add_sensor(
        gs.sensors.ContactForce(
            entity_idx=box_on_floor.idx,
        )
    )
    force_sensor_filtered = scene.add_sensor(
        gs.sensors.ContactForce(
            entity_idx=box_on_floor.idx,
            filter_link_idx=(floor.link_start,),
        )
    )
    scene.build(n_envs=2)
    box.set_pos(
        (
            (0.0, 0.5, 0.1),  # box not touching box_on_floor
            (0.0, 0.0, 0.3),  # box on top of box_on_floor
        )
    )
    for _ in range(20):  # make sure the boxes are stably resting
        scene.step()
    data = sensor.read()
    filtered_data = sensor_filtered.read()
    assert data[0], "Contact sensor should detect contact with the floor"
    assert not filtered_data[0], "Contact sensor with filter_link_idx should filter out contact with the floor"
    assert data[1], "Contact sensor should detect contact with the box"
    assert filtered_data[1], "Contact sensor with filter_link_idx should still detect contact with the box"

    force = force_sensor.read()
    force_filtered = force_sensor_filtered.read()
    # env 0: box_on_floor only touches the floor, which supports it (+z).
    assert force[0, 2] > 1.0, "ContactForce should report the upward floor support force"
    # filtering the floor (the only contact) leaves zero force
    assert_allclose(force_filtered[0], 0.0, tol=tol)
    # env 1: box_on_floor touches the floor (below, +z support) and the top box (above, -z push).
    assert force[1, 2] > 1.0, "net contact force on box_on_floor is upward (floor support exceeds top-box weight)"
    assert force_filtered[1, 2] < -1.0, "filtering the floor leaves only the top box's downward push"
    # filtering the floor must change the result
    with np.testing.assert_raises(AssertionError):
        assert_allclose(force[1], force_filtered[1], tol=tol)


@pytest.mark.required
@pytest.mark.parametrize("coupler", ["legacy", "sap"])
@pytest.mark.parametrize("n_envs", [0, 2])
def test_deformable_vertices_force(coupler, n_envs, show_viewer):
    BOX_SIZE = 0.1
    RHO = 1000.0
    PLATE_SIZE = (0.12, 0.12, 0.02)
    PLATE_RHO = 2000.0
    GRAVITY = 9.81
    VEL_X = 1.0

    is_sap = coupler == "sap"
    scene = gs.Scene(
        sim_options=gs.options.SimOptions(
            dt=1e-2,
            substeps=10,
            gravity=(0.0, 0.0, -GRAVITY),
        ),
        fem_options=gs.options.FEMOptions(
            use_implicit_solver=is_sap,
            damping=20.0,
        ),
        coupler_options=gs.options.SAPCouplerOptions() if is_sap else None,
        viewer_options=gs.options.ViewerOptions(
            camera_pos=(0.4, -0.4, 0.3),
            camera_lookat=(0.0, 0.0, 0.05),
        ),
        show_viewer=show_viewer,
    )
    ground = scene.add_entity(
        morph=gs.morphs.Plane(),
    )
    box = scene.add_entity(
        morph=gs.morphs.Box(
            size=(BOX_SIZE, BOX_SIZE, BOX_SIZE),
            pos=(0.0, 0.0, 0.07),
        ),
        material=gs.materials.FEM.Elastic(
            E=1e5,
            nu=0.3,
            rho=RHO,
        ),
    )
    # A frictionless plate wider than the box, waiting beside it
    plate = scene.add_entity(
        morph=gs.morphs.Box(
            size=PLATE_SIZE,
            pos=(0.3, 0.0, 0.5 * PLATE_SIZE[2]),
        ),
        material=gs.materials.Rigid(
            rho=PLATE_RHO,
            coup_friction=0.0,
        ),
    )
    sensor = scene.add_sensor(
        gs.sensors.DeformableContact(
            entity_idx=box.idx,
        )
    )
    scene.build(n_envs=n_envs)

    # The legacy coupler stops the vertices at the surface within each substep, while the SAP coupler solves the
    # contacts with the elasticity of the box, to its solver tolerance, its friction holding the base from spreading
    # under the weight and its friction law regularized near sticking
    tol_force = 1e-4 if is_sap else 5e-3
    atol_force_sum = 5e-4 if is_sap else 1e-4
    tol_pressure = 2e-2 if is_sap else 5e-2
    slip_ratio_rest_max = 0.5 if is_sap else 0.2
    atol_friction = 5e-3 if is_sap else 5e-6
    tol_slip_ratio = 2e-2 if is_sap else 2e-5
    is_surface = torch.zeros(box.n_vertices, dtype=torch.bool, device=gs.device)
    is_surface[np.unique(box.surface_triangles)] = True

    # At rest on the ground, the normal forces on the bottom vertices carry the weight of the box, the pressure being its
    # weight over its base, and the friction holds the vertices below sliding
    weight = RHO * BOX_SIZE**3 * GRAVITY
    for _ in range(60):
        scene.step()
    force, normal_force, pressure, slip_ratio = sensor.read()
    is_base = box.get_verts_pos()[..., 2] < 0.5 * BOX_SIZE
    is_in_contact = normal_force > 0.0
    assert_equal(is_in_contact, is_base & is_surface)
    assert_allclose(normal_force.sum(dim=-1), weight, tol=tol_force)
    assert_allclose(force.sum(dim=-2)[..., :2], 0.0, atol=atol_force_sum * weight)
    assert_equal(force[~is_in_contact], 0.0)
    pressure_mean = (pressure * is_in_contact).sum(dim=-1) / is_in_contact.sum(dim=-1)
    assert_allclose(pressure_mean, weight / BOX_SIZE**2, tol=tol_pressure)
    assert (slip_ratio < slip_ratio_rest_max).all()

    # Under the SAP coupler, the contacts with the ground and with the other rigid geoms are two kinds, so a rigid plate
    # resting on the box loads its top vertices with its weight, and the base with both weights, to the solver
    # tolerance. Under the legacy coupler, the ground is a rigid geom like the plate.
    if is_sap:
        plate_weight = PLATE_RHO * np.prod(PLATE_SIZE) * GRAVITY
        plate.set_pos((0.0, 0.0, BOX_SIZE + 0.5 * PLATE_SIZE[2]))
        for _ in range(60):
            scene.step()
        _, normal_force, _, _ = sensor.read()
        is_base = box.get_verts_pos()[..., 2] < 0.5 * BOX_SIZE
        assert_allclose((normal_force * ~is_base).sum(dim=-1), plate_weight, tol=5e-3)
        assert_allclose((normal_force * is_base).sum(dim=-1), weight + plate_weight, tol=5e-3)

    # Sliding, the vertices of the base take the Coulomb friction, against the motion. The friction coefficient of a
    # contact with the ground is that of the ground under the legacy coupler, and that of the box under the SAP coupler.
    box.set_velocity((VEL_X, 0.0, 0.0))
    scene.step()
    force, normal_force, _, slip_ratio = sensor.read()
    is_in_base = (normal_force > 0.0) & (box.get_verts_pos()[..., 2] < 0.5 * BOX_SIZE)
    friction_coef = box.material.friction_mu if is_sap else ground.material.coup_friction
    assert_allclose(force[..., 0] * is_in_base, -friction_coef * normal_force * is_in_base, atol=atol_friction)
    assert_allclose(slip_ratio[is_in_base], 1.0, tol=tol_slip_ratio)


@pytest.mark.required
@pytest.mark.parametrize("n_envs", [0, 2])
def test_deformable_particles_force(n_envs, show_viewer):
    BOX_SIZE = 0.1
    RHO = 1000.0
    GRAVITY = 9.81
    VEL_X = 1.0
    WEIGHT = RHO * BOX_SIZE**3 * GRAVITY

    scene = gs.Scene(
        sim_options=gs.options.SimOptions(
            dt=2e-3,
            substeps=10,
            gravity=(0.0, 0.0, -GRAVITY),
        ),
        mpm_options=gs.options.MPMOptions(
            lower_bound=(-0.3, -0.3, -0.05),
            upper_bound=(0.3, 0.3, 0.2),
            grid_density=64,
        ),
        viewer_options=gs.options.ViewerOptions(
            camera_pos=(0.4, -0.4, 0.3),
            camera_lookat=(0.0, 0.0, 0.05),
        ),
        show_viewer=show_viewer,
    )
    ground = scene.add_entity(
        morph=gs.morphs.Plane(),
    )
    box = scene.add_entity(
        morph=gs.morphs.Box(
            size=(BOX_SIZE, BOX_SIZE, BOX_SIZE),
            pos=(0.0, 0.0, 0.5 * BOX_SIZE),
        ),
        material=gs.materials.MPM.Elastic(
            E=1e5,
            nu=0.3,
            rho=RHO,
        ),
    )
    sensor = scene.add_sensor(
        gs.sensors.DeformableContact(
            entity_idx=box.idx,
        )
    )
    with pytest.raises(gs.GenesisException, match="requires a valid entity_idx"):
        scene.add_sensor(gs.sensors.DeformableContact())
    with pytest.raises(gs.GenesisException, match="neither a FEMEntity nor a MPMEntity"):
        scene.add_sensor(gs.sensors.DeformableContact(entity_idx=ground.idx))
    scene.build(n_envs=n_envs)

    dx = scene.sim.mpm_solver.dx
    mass = box.get_mass()[..., None]
    gravity_force = mass * torch.tensor([0.0, 0.0, -GRAVITY], dtype=gs.tc_float, device=gs.device)
    atol_momentum = (2e-15 if gs.EPS < 1e-10 else 2e-6) * scene.sim.dt * WEIGHT

    # The box bounces on the ground, undamped. Over every step, the forces on its particles are those that change its
    # momentum besides gravity, and the particles within the stencil of the cells in contact, one and a half cells deep
    # from the lowest particle, share them. The normal stress of the base particles is the share of the mean contact
    # pressure that the material above their centers weighs, the top of the box lying as far above the top particles as
    # the base particles lie above the ground.
    pressure_base_sum = pressure_base_expected_sum = 0.0
    for _ in range(100):
        vel_prev = box.get_particles_vel()
        scene.step()
        force, normal_force, pressure, slip_ratio = sensor.read()
        momentum_change = mass / box.n_particles * (box.get_particles_vel() - vel_prev).sum(dim=-2)
        momentum_change_expected = scene.sim.dt * (force.sum(dim=-2) + gravity_force)
        assert_allclose(momentum_change, momentum_change_expected, atol=atol_momentum)
        pos_z = box.get_particles_pos()[..., 2]
        pos_z_min = pos_z.min(dim=-1, keepdim=True).values
        is_in_contact = normal_force > 0.0
        assert (pos_z[is_in_contact] - pos_z_min.expand_as(pos_z)[is_in_contact] < 1.5 * dx).all()
        assert_equal(force[~is_in_contact], 0.0)
        assert_equal(pressure[~is_in_contact], 0.0)
        is_base = pos_z < pos_z_min + 0.25 * dx
        pos_z_base = (pos_z * is_base).sum(dim=-1) / is_base.sum(dim=-1)
        height = pos_z.max(dim=-1).values + pos_z_min[..., 0]
        pressure_base_sum = pressure_base_sum + (pressure * is_base).sum(dim=-1) / is_base.sum(dim=-1)
        pressure_base_expected_sum = pressure_base_expected_sum + (
            normal_force.sum(dim=-1) / BOX_SIZE**2 * (1.0 - pos_z_base / height)
        )
    assert_allclose(pressure_base_sum, pressure_base_expected_sum, tol=1e-1)

    # Sliding, the particles in contact take the Coulomb friction of the ground, against the motion
    box.set_velocity((VEL_X, 0.0, 0.0))
    scene.step()
    force, normal_force, _, slip_ratio = sensor.read()
    is_loaded = normal_force > 1e-6 * WEIGHT
    friction_coef = ground.material.coup_friction
    assert_allclose(force[..., 0] * is_loaded, -friction_coef * normal_force * is_loaded, atol=2e-8 * WEIGHT)
    assert_allclose(slip_ratio[is_loaded], 1.0, tol=5e-5)


@pytest.mark.required
@pytest.mark.parametrize("n_envs", [0, 2])
def test_deformable_link_force(n_envs, show_viewer):
    BOX_SIZE = 0.1
    RHO = 1000.0
    PLATE_SIZE = (0.16, 0.16, 0.02)
    GRAVITY = 9.81
    VEL_X = 1.0
    WEIGHT = RHO * BOX_SIZE**3 * GRAVITY

    scene = gs.Scene(
        sim_options=gs.options.SimOptions(
            dt=2e-3,
            substeps=10,
            gravity=(0.0, 0.0, -GRAVITY),
        ),
        mpm_options=gs.options.MPMOptions(
            lower_bound=(-0.45, -0.15, -0.05),
            upper_bound=(-0.05, 0.15, 0.25),
            grid_density=64,
        ),
        viewer_options=gs.options.ViewerOptions(
            camera_pos=(0.0, -0.8, 0.4),
            camera_lookat=(0.0, 0.0, 0.05),
        ),
        show_viewer=show_viewer,
    )
    ground = scene.add_entity(
        morph=gs.morphs.Plane(),
    )
    # The plates turn their frames a quarter turn about the vertical, which the sensors read their forces in
    plate_mpm = scene.add_entity(
        morph=gs.morphs.Box(
            size=PLATE_SIZE,
            pos=(-0.25, 0.0, 0.5 * PLATE_SIZE[2]),
            euler=(0.0, 0.0, 90.0),
            fixed=True,
        ),
    )
    plate_fem = scene.add_entity(
        morph=gs.morphs.Box(
            size=PLATE_SIZE,
            pos=(0.25, 0.0, 0.5 * PLATE_SIZE[2]),
            euler=(0.0, 0.0, 90.0),
            fixed=True,
        ),
    )
    box_mpm = scene.add_entity(
        morph=gs.morphs.Box(
            size=(BOX_SIZE, BOX_SIZE, BOX_SIZE),
            pos=(-0.25, 0.0, PLATE_SIZE[2] + 0.5 * BOX_SIZE),
        ),
        material=gs.materials.MPM.Elastic(
            E=1e5,
            nu=0.3,
            rho=RHO,
        ),
    )
    box_fem = scene.add_entity(
        morph=gs.morphs.Box(
            size=(BOX_SIZE, BOX_SIZE, BOX_SIZE),
            pos=(0.25, 0.0, PLATE_SIZE[2] + 0.5 * BOX_SIZE),
        ),
        material=gs.materials.FEM.Elastic(
            E=1e5,
            nu=0.3,
            rho=RHO,
        ),
    )
    sensor_mpm = scene.add_sensor(
        gs.sensors.DeformableContact(
            entity_idx=box_mpm.idx,
        )
    )
    sensor_fem = scene.add_sensor(
        gs.sensors.DeformableContact(
            entity_idx=box_fem.idx,
        )
    )
    sensor_plate_mpm = scene.add_sensor(
        gs.sensors.DeformableContactForce(
            entity_idx=plate_mpm.idx,
        )
    )
    sensor_plate_fem = scene.add_sensor(
        gs.sensors.DeformableContactForce(
            entity_idx=plate_fem.idx,
        )
    )
    sensor_ground = scene.add_sensor(
        gs.sensors.DeformableContactForce(
            entity_idx=ground.idx,
        )
    )
    scene.build(n_envs=n_envs)

    # The box on each plate falls on it, then slides along the world x axis. Over every step, each plate takes the
    # opposite of the forces on the particles or the vertices of its box, and the ground, which no box touches, none.
    atol = (1e-15 if gs.EPS < 1e-10 else 1e-6) * WEIGHT
    for i_step in range(10):
        if i_step == 9:
            box_mpm.set_velocity((VEL_X, 0.0, 0.0))
            box_fem.set_velocity((VEL_X, 0.0, 0.0))
        scene.step()
        plates_sensing = ((sensor_plate_mpm, plate_mpm, sensor_mpm), (sensor_plate_fem, plate_fem, sensor_fem))
        for sensor_plate, plate, sensor_box in plates_sensing:
            plate_force = gu.transform_by_quat(sensor_plate.read(), plate.get_quat())
            box_force = sensor_box.read().force.sum(dim=-2)
            assert_allclose(plate_force, -box_force, atol=atol)
        assert_equal(sensor_ground.read(), 0.0)
