# SPDX-FileCopyrightText: Copyright (c) 2026 SpaceAI
# SPDX-License-Identifier: Apache-2.0
# Added by SpaceAI (2026) to the fork of Genesis: the hyperelastic materials resting on the ground, and their stress.
import argparse
import os

import genesis as gs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-v", "--vis", action="store_true", help="Show visualization GUI")
    parser.add_argument("-g", "--gpu", action="store_true", help="Run on GPU instead of CPU")
    args = parser.parse_args()

    gs.init(backend=gs.gpu if args.gpu else gs.cpu, precision="64", logging_level="warning")

    BOX_SIZE = 0.1
    RHO = 1000.0
    GRAVITY = 9.81
    NU = 0.3
    n_steps = 60 if "PYTEST_VERSION" not in os.environ else 5

    scene = gs.Scene(
        sim_options=gs.options.SimOptions(
            dt=1e-2,
            substeps=10,
            gravity=(0.0, 0.0, -GRAVITY),
        ),
        fem_options=gs.options.FEMOptions(
            damping=20.0,
        ),
        viewer_options=gs.options.ViewerOptions(
            camera_pos=(0.3, -0.9, 0.4),
            camera_lookat=(0.3, 0.0, 0.05),
        ),
        show_viewer=args.vis,
    )
    scene.add_entity(
        morph=gs.morphs.Plane(),
    )
    # Three rubbers of the same small-strain shear modulus, 40 kPa, each described by one of the hyperelastic models
    materials = {
        "Yeoh": gs.materials.FEM.Yeoh(c10=2e4, c20=-1e3, c30=1e2, nu=NU, rho=RHO),
        "Mooney-Rivlin": gs.materials.FEM.MooneyRivlin(c10=1.5e4, c01=5e3, nu=NU, rho=RHO),
        "Ogden": gs.materials.FEM.Ogden(mus=(3.7e4, 1e3, -1e3), alphas=(2.0, 4.0, -2.0), nu=NU, rho=RHO),
    }
    cubes = {
        name: scene.add_entity(
            morph=gs.morphs.Box(
                size=(BOX_SIZE, BOX_SIZE, BOX_SIZE),
                pos=(0.3 * i_m, 0.0, 0.07),
            ),
            material=material,
        )
        for i_m, (name, material) in enumerate(materials.items())
    }
    scene.build()

    for _ in range(n_steps):
        scene.step()

    # At rest, the volume average of the vertical stress balances the weight above the ground, -rho * g * z_c for the
    # height z_c of the center of mass
    print(
        f"{'model':>14} {'height (m)':>11} {'mean sigma_zz (Pa)':>19} {'-rho g z_c (Pa)':>16} {'max von Mises (Pa)':>19}"
    )
    for name, cube in cubes.items():
        verts_pos = cube.get_verts_pos()
        elements_pos = verts_pos[cube.get_el2v()]
        elements_vol = (elements_pos[:, :3] - elements_pos[:, 3:]).det().abs() / 6.0
        com_z = (elements_pos.mean(dim=-2)[:, 2] * elements_vol).sum() / elements_vol.sum()
        sigma_zz_mean = (cube.get_cauchy_stress()[:, 2, 2] * elements_vol).sum() / elements_vol.sum()
        von_mises_max = cube.get_von_mises_stress().max()
        print(
            f"{name:>14} {verts_pos[:, 2].mean():11.4f} {sigma_zz_mean:19.1f} {-RHO * GRAVITY * com_z:16.1f} "
            f"{von_mises_max:19.1f}"
        )


if __name__ == "__main__":
    main()
