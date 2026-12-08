# SPDX-FileCopyrightText: Copyright (c) 2026 SpaceAI
# SPDX-License-Identifier: Apache-2.0
# Added by SpaceAI (2026) to the fork of Genesis: the contact forces of a grasped MPM entity, per particle and finger.
import argparse
import os

import numpy as np

import genesis as gs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-v", "--vis", action="store_true", help="Show visualization GUI")
    parser.add_argument("-g", "--gpu", action="store_true", help="Run on GPU instead of CPU")
    parser.add_argument("-m", "--material", choices=("tofu", "dough"), default="tofu", help="Material of the block")
    args = parser.parse_args()

    gs.init(backend=gs.gpu if args.gpu else gs.cpu, logging_level="warning")

    is_short = "PYTEST_VERSION" in os.environ
    n_close_steps, n_lift_steps = (5, 5) if is_short else (100, 200)

    scene = gs.Scene(
        sim_options=gs.options.SimOptions(
            dt=5e-3,
            substeps=15,
        ),
        mpm_options=gs.options.MPMOptions(
            lower_bound=(0.55, -0.1, -0.05),
            upper_bound=(0.75, 0.1, 0.3),
            grid_density=128,
        ),
        viewer_options=gs.options.ViewerOptions(
            camera_pos=(1.2, -0.8, 0.6),
            camera_lookat=(0.65, 0.0, 0.1),
        ),
        show_viewer=args.vis,
    )
    scene.add_entity(
        morph=gs.morphs.Plane(),
    )
    # A soft tofu recovers its shape, while a dough keeps the dents of the fingers once its stress reaches the yield one
    if args.material == "tofu":
        material = gs.materials.MPM.Elastic(
            E=3e4,
            nu=0.3,
            rho=1050.0,
        )
    else:
        material = gs.materials.MPM.ElastoPlastic(
            E=3e4,
            nu=0.3,
            rho=1200.0,
            von_mises_yield_stress=3e3,
        )
    block = scene.add_entity(
        morph=gs.morphs.Box(
            size=(0.04, 0.04, 0.04),
            pos=(0.65, 0.0, 0.02),
        ),
        material=material,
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
            entity_idx=block.idx,
        )
    )
    # The force of the block on each finger, in the frame of the finger
    fingers_contact = [
        scene.add_sensor(
            gs.sensors.DeformableContactForce(
                entity_idx=franka.idx,
                link_idx_local=franka.get_link(name).idx_local,
            )
        )
        for name in ("left_finger", "right_finger")
    ]
    scene.build()

    motors_dof = np.arange(7)
    fingers_dof = np.arange(7, 9)
    franka.set_dofs_kp([4500, 4500, 3500, 3500, 2000, 2000, 2000, 100, 100])
    franka.set_dofs_kv([450, 450, 350, 350, 200, 200, 200, 10, 10])
    end_effector = franka.get_link("hand")

    # Open above the block, then squeeze it with a force of 1 N on each finger and lift
    qpos = franka.inverse_kinematics(link=end_effector, pos=(0.65, 0.0, 0.135), quat=(0.0, 1.0, 0.0, 0.0))
    qpos[-2:] = 0.03
    franka.set_qpos(qpos)
    franka.control_dofs_position(qpos[:-2], motors_dof)
    franka.control_dofs_force([-1.0, -1.0], fingers_dof)
    for _ in range(n_close_steps):
        scene.step()
    for i in range(n_lift_steps):
        qpos = franka.inverse_kinematics(
            link=end_effector, pos=(0.65, 0.0, 0.135 + 0.0005 * i), quat=(0.0, 1.0, 0.0, 0.0)
        )
        franka.control_dofs_position(qpos[:-2], motors_dof)
        scene.step()

    force, normal_force, pressure, slip_ratio = contact.read()
    is_in_contact = normal_force > 0.0
    print(f"block height: {block.get_particles_pos()[:, 2].mean():.4f} m")
    print(f"particles in contact: {is_in_contact.sum()}, total grip force: {normal_force.sum():.2f} N")
    print(f"vertical force on the block: {force[:, 2].sum():.3f} N, its weight: {block.get_mass()[0] * 9.81:.3f} N")
    print(f"largest pressure: {pressure.max():.0f} Pa, largest slip ratio: {slip_ratio.max():.2f}")
    for name, finger_contact in zip(("left", "right"), fingers_contact):
        print(f"force of the block on the {name} finger, in its frame: {finger_contact.read().tolist()} N")


if __name__ == "__main__":
    main()
