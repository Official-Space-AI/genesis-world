# SPDX-FileCopyrightText: Copyright (c) 2026 SpaceAI
# SPDX-License-Identifier: Apache-2.0
# Added by SpaceAI (2026) to the fork of Genesis: the recording of the images and the physical ground truth of a grasp.
import argparse
import os

import numpy as np

import genesis as gs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-v", "--vis", action="store_true", help="Show visualization GUI")
    parser.add_argument("-g", "--gpu", action="store_true", help="Run on GPU instead of CPU")
    parser.add_argument("-o", "--output", default="out/grasp_data.h5", help="Path of the HDF5 file to write")
    args = parser.parse_args()

    gs.init(backend=gs.gpu if args.gpu else gs.cpu, logging_level="warning")

    is_short = "PYTEST_VERSION" in os.environ
    n_close_steps, n_lift_steps = (5, 5) if is_short else (60, 120)

    scene = gs.Scene(
        sim_options=gs.options.SimOptions(
            dt=1e-2,
            substeps=10,
        ),
        # The fine mesh the fingers need is too stiff for the explicit solver at this time step
        fem_options=gs.options.FEMOptions(
            use_implicit_solver=True,
        ),
        viewer_options=gs.options.ViewerOptions(
            camera_pos=(1.2, -0.8, 0.6),
            camera_lookat=(0.6, 0.0, 0.1),
        ),
        show_viewer=args.vis,
    )
    scene.add_entity(
        morph=gs.morphs.Plane(),
    )
    # The rigid geoms push the surface vertices of a FEM entity, so the surface of the cube is refined for the narrow
    # fingers to meet vertices
    cube = scene.add_entity(
        morph=gs.morphs.Box(
            size=(0.05, 0.05, 0.05),
            pos=(0.65, 0.0, 0.025),
            nobisect=False,
            maxvolume=2e-6,
        ),
        # A soft rubber, its small-strain shear modulus 2 * c10 = 34 kPa
        material=gs.materials.FEM.Yeoh(
            c10=1.7e4,
            c20=-5e2,
            c30=1e2,
            nu=0.45,
            rho=1000.0,
        ),
    )
    franka = scene.add_entity(
        morph=gs.morphs.MJCF(
            file="xml/franka_emika_panda/panda.xml",
        ),
        material=gs.materials.Rigid(
            coup_friction=1.0,
        ),
    )
    contact = scene.add_sensor(
        gs.sensors.DeformableContact(
            entity_idx=cube.idx,
        )
    )
    camera = scene.add_camera(
        res=(320, 240),
        pos=(1.0, -0.6, 0.5),
        lookat=(0.65, 0.0, 0.05),
        fov=40,
        GUI=False,
    )

    # Each sample holds the images of the camera and the physical ground truth of the cube on one timeline: the stress
    # and the deformation gradient of its elements, and the contact forces on its vertices
    scene.add_recorder(
        data_func=lambda: {
            "camera": dict(
                zip(("rgb", "depth", "segmentation"), camera.render(rgb=True, depth=True, segmentation=True))
            ),
            "cube": {
                "verts_pos": cube.get_verts_pos(),
                "cauchy_stress": cube.get_cauchy_stress(),
                "von_mises_stress": cube.get_von_mises_stress(),
                "deformation_gradient": cube.get_deformation_gradient(),
                "contact": contact.read(),
            },
            "franka": {"qpos": franka.get_qpos()},
        },
        rec_options=gs.recorders.GraspDataFile(
            filename=args.output,
            hz=20.0,
            metadata={
                "object": "cube, 0.05 m",
                "material": {"model": "yeoh", "c10": 1.7e4, "c20": -5e2, "c30": 1e2, "nu": 0.45, "rho": 1000.0},
                "gripper": "franka_emika_panda",
            },
        ),
    )
    scene.build()

    motors_dof = np.arange(7)
    fingers_dof = np.arange(7, 9)
    franka.set_dofs_kp([4500, 4500, 3500, 3500, 2000, 2000, 2000, 100, 100])
    franka.set_dofs_kv([450, 450, 350, 350, 200, 200, 200, 10, 10])
    end_effector = franka.get_link("hand")

    # Open above the cube, then close the fingers 2.5 mm into each side of the cube and lift
    qpos = franka.inverse_kinematics(link=end_effector, pos=(0.65, 0.0, 0.13), quat=(0.0, 1.0, 0.0, 0.0))
    qpos[-2:] = 0.04
    franka.set_qpos(qpos)
    franka.control_dofs_position(qpos[:-2], motors_dof)
    franka.control_dofs_position([0.0225, 0.0225], fingers_dof)
    for _ in range(n_close_steps):
        scene.step()
    for i in range(n_lift_steps):
        qpos = franka.inverse_kinematics(
            link=end_effector, pos=(0.65, 0.0, 0.13 + 0.001 * i), quat=(0.0, 1.0, 0.0, 0.0)
        )
        franka.control_dofs_position(qpos[:-2], motors_dof)
        scene.step()

    _, normal_force, _, slip_ratio = contact.read()
    print(f"cube height: {cube.get_verts_pos()[:, 2].mean():.4f} m")
    print(f"total grip force: {normal_force.sum():.2f} N, largest slip ratio: {slip_ratio.max():.2f}")
    print(f"largest von Mises stress: {cube.get_von_mises_stress().max():.0f} Pa")
    scene.stop_recording()


if __name__ == "__main__":
    main()
