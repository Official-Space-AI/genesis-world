# SpaceAI fork of Genesis: release notes

## Unreleased

### New features

* `gs.sensors.DeformableContact(entity_idx=...)` senses the particles of a MPM entity too, under the legacy coupler,
  for soft bodies such as tofu or dough. Its reading holds, per particle in the order of the particles of the entity,
  the same four quantities as for a FEM vertex:
  * `force`: the force the rigid geoms exert on the particle, in N, in the world frame, averaged over the step;
  * `normal_force`: its part along the normals of the geoms, in N;
  * `pressure`: the normal stress of the particle along the normal of the contact, in Pa, from its Cauchy stress;
  * `slip_ratio`: the tangential force over the largest one the friction of the geoms bears, from 0 to 1.

  The legacy coupler records, for each cell of the MPM grid, the momentum the rigid geoms give it in each substep, and
  splits it among the particles of the cell in proportion to the mass each of them brings to the cell. The forces on
  the particles of an entity then sum exactly to the momentum the geoms give it, and each of them follows the Coulomb
  law of the cell. `LegacyCoupler.get_mpm_particles_contact` returns the force, the normal force, the normal and the
  slip ratio of every MPM particle. A scene records these quantities only when a sensor senses a MPM entity.
* `gs.sensors.DeformableContactForce(entity_idx=..., link_idx_local=...)`, a new sensor of the total force the FEM and
  MPM entities exert on a rigid link through their contacts, averaged over the step, in the local frame of the link,
  such as the force of a block of tofu on each finger of a gripper. With the sensor `ContactForce` of the same link,
  which reads its contacts with the other rigid links, it gives the total contact force on the link. The legacy coupler
  adds the momentum of every contact of a FEM vertex or a cell of the MPM grid with a rigid link to exact sums per link,
  whose result is the same whatever the order of the threads, so that the force on a link is the exact opposite of the
  forces that `DeformableContact` reads from it. `LegacyCoupler.get_links_deformable_force` returns the force on every
  link in the world frame. A scene records it only when a sensor senses a link.
* `LegacyCoupler.get_fem_verts_contact` and `SAPCoupler.get_fem_verts_contact` return a `PointsContact`, which adds the
  mean normal of the geoms at each vertex to the force, the normal force and the slip ratio. Code that unpacked their
  result into three values unpacks four.
* The slip ratio of a FEM vertex under the legacy coupler is clamped to 1, as under the SAP coupler and as documented.

### Limitations

* The force on one MPM particle depends on the grid: the particles within about one cell of the surface in contact
  share the force, while their sum and the friction law hold on any grid. The pressure follows the stress of the
  material, and so depends on the grid as much as the MPM solution does.
* The MPM contacts are recorded under the legacy coupler with `enable_CPIC=False`. The SAP and IPC couplers, and the
  contacts with SPH and PBD, are left for a later release.
* `DeformableContactForce` reads the contacts under the legacy coupler. The SAP coupler is left for a later release.
* Sensing a MPM entity stores four quantities for every cell of the MPM grid in every environment, and computes the
  stress of the sensed particles at every step.

### Examples

* `examples/sensors/mpm_contact_franka.py`: a Franka arm squeezes a block of tofu (`--material tofu`, elastic) or of
  dough (`--material dough`, elasto-plastic with a von Mises yield stress) with 1 N on each finger and lifts it, then
  prints the grip force, the vertical contact force against the weight of the block, the largest pressure and the
  largest slip ratio, and the force of the block on each finger in the frame of the finger.

### Modified files

* `genesis/engine/couplers/legacy_coupler.py`
* `genesis/engine/couplers/sap_coupler.py`
* `genesis/engine/sensors/deformable_contact.py`
* `genesis/options/sensors/options.py`
* `examples/sensors/mpm_contact_franka.py` (new)
* `tests/sensors/test_contact.py`

### Checks

* The CPU job of the SpaceAI checks runs the examples of the fork in their short mode.
* The CPU job of the SpaceAI checks runs every test of the fork, and reports the share of the Python statements the
  fork adds or changes in `genesis/` that they run, against the upstream commit of the base. It fails below 90%. The
  bodies of the Quadrants kernels are left out of the count.

### Tests

* `test_deformable_particles_force`: a MPM block bouncing on the ground, with and without parallel environments. At
  every step, the change of the momentum of its particles equals the step times the sum of the sensed forces and of
  gravity, the particles in contact lie within the stencil of the cells in contact, and the particles out of contact
  read 0. Over the run, the mean normal stress of the base particles matches the share of the mean contact pressure
  that the material above their centers weighs, within 10% (measured 5.1% on CPU and GPU). Sliding, every loaded
  particle takes the Coulomb friction of the ground against the motion, at a slip ratio of 1. The sensor refuses an
  entity index out of range and an entity that is neither FEM nor MPM.
* `test_deformable_link_force`: a MPM block and a FEM block fall on two fixed plates turned a quarter turn about the
  vertical, then slide on them, with and without parallel environments. At every step, the force each plate senses,
  turned to the world frame, is the opposite of the sum of the forces on the particles or the vertices of its block,
  within 1e-15 (64 bits) or 1e-6 (32 bits) of the weight of a block, and the ground, which no block touches, senses 0.

## v1.0.0-spaceai

This fork adds to Genesis the components that generate grasp data of deformable objects with their physical ground
truth:

* three constitutive models of the FEM solver, Yeoh, Ogden and Mooney-Rivlin;
* getters of the Cauchy stress, of the von Mises stress and of the deformation gradient of the FEM elements and of the
  MPM particles;
* `DeformableContact`, a sensor of the contact force, pressure and slip ratio of each vertex of a FEM entity touched by
  rigid geoms, under the legacy and the SAP couplers;
* `GraspDataFile`, a recorder writing camera images and physical quantities on one timeline into an HDF5 file with a
  YAML description;
* examples of the three models and of the recording of a grasp.

The three models are the basic implementation of the open-source layer. The models Genesis already had (`linear`,
`linear_corotated`, `stable_neohookean` for FEM, `corotation`, `neohooken` and the plastic materials for MPM) are
unchanged.

### Base

* Upstream: [Genesis-Embodied-AI/genesis-world](https://github.com/Genesis-Embodied-AI/genesis-world), release
  `v1.5.0`, commit `4a8ee4bbf8b19020ec4073fa01769d3d02f7d9ac` (2026-11-23).
* Branch: `spaceai/v1.0`. Tag: `v1.0.0-spaceai`.
* Package version: `1.5.0+spaceai.1.0.0`, which `gs.__version__` reports. The local label `spaceai.1.0.0` tells the fork
  from upstream `1.5.0`; to a version requirement, such as `genesis-world==1.5.0`, both are the same version.
* Dependencies: those of upstream v1.5.0, plus the optional extra `grasp` (h5py, BSD-3-Clause, and PyYAML, MIT) that
  the `GraspDataFile` recorder needs. A plain install pulls neither.

### New features

* `gs.materials.FEM.Yeoh`, `gs.materials.FEM.MooneyRivlin` and `gs.materials.FEM.Ogden`: hyperelastic FEM materials
  set by their own coefficients and a Poisson ratio.
* `FEMEntity.get_cauchy_stress(elements_idx_local=None, envs_idx=None)`: the Cauchy stress of the elements of an
  entity.
  * The stress is sigma = P F^T / J. P is the first Piola-Kirchhoff stress of the constitutive model at the current
    deformation gradient F, and J = det(F).
  * The unit is Pa and the frame is the world frame. The tensor is symmetric for every model but `linear`, whose
    first Piola-Kirchhoff stress is linear in F, so that its Cauchy stress is not symmetric under a general
    deformation.
  * The shape is `(n_envs, n_elements, 3, 3)` for a scene with parallel environments, and `(n_elements, 3, 3)` for a
    scene without them, as for the other getters of Genesis.
  * The result depends on the current vertex positions alone, whichever FEM solver runs. The getter works for every
    FEM model and includes the active stress of a muscle. The stiffness damping is left out.
* `MPMEntity.get_cauchy_stress(particles_idx_local=None, envs_idx=None)`: the Cauchy stress of the particles of an
  entity, of shape `(n_envs, n_particles, 3, 3)`.
  * The stress is the Kirchhoff stress tau the material gives at the current deformation gradient F and plastic volume
    ratio, divided by J = det(F). It works for every MPM material and includes the active stress of a muscle.
  * A viscous liquid gives its pressure alone, its viscous stress depending on the velocity gradient within a substep.
* `FEMEntity.get_von_mises_stress` and `MPMEntity.get_von_mises_stress`: the von Mises equivalent stress,
  sqrt(3/2 s : s) with s the deviator of the symmetric part of the Cauchy stress, as a measure of the risk of damage.
  `genesis.utils.geom.von_mises_stress` computes it from any stress tensor.
* `FEMEntity.get_deformation_gradient` and `MPMEntity.get_deformation_gradient`: the deformation gradient F of the
  elements at the current vertex positions, and that of the particles (its elastic part for a plastic material), of
  shape `(n_envs, n, 3, 3)`.
* `gs.sensors.DeformableContact(entity_idx=...)`: a sensor of the contact of each vertex of a FEM entity with the rigid
  geoms, averaged over the step. Its reading holds, per vertex in the order of the vertices of the entity:
  * `force`: the force the rigid geoms exert on the vertex, in N, in the world frame;
  * `normal_force`: its part along the normals of the geoms, in N;
  * `pressure`: the normal force over a third of the area of the incident surface triangles whose vertices are all in
    contact, in Pa;
  * `slip_ratio`: the tangential force over the largest one the friction of the geoms bears, from 0 (sticking without
    tangential load) to 1 (sliding).
  The legacy coupler, the default one, records the momentum it gives each surface vertex, with the mass of the vertex,
  and `LegacyCoupler.get_fem_verts_contact` returns the force, the normal force and the slip ratio of every vertex.
  The SAP coupler records the impulse of each of its contacts with the floor and the rigid geoms on the surface
  vertices of the element the contact lies in, in proportion to their weights in the contact point, and
  `SAPCoupler.get_fem_verts_contact` returns the same quantities. Under the SAP coupler, the ground counts as a rigid
  geom for the sensor, and the friction coefficient of a contact with the ground is the `friction_mu` of the FEM
  material.
* The legacy coupler applies to the rigid links the opposite of the momentum the FEM surface vertices gain from them, so
  that the contacts conserve momentum. In upstream v1.5.0, the links take a momentum computed from shares of the
  triangle masses instead: a FEM cube resting on a rigid table loads it with about two thirds of its weight.
* `gs.recorders.GraspDataFile(filename=..., metadata=..., compression=True)`: a recorder for `scene.add_recorder`. Each
  sample is a dict of arrays, nested or not, such as camera images and the stress, deformation gradient and contact of
  an entity. Each array becomes an HDF5 dataset whose first axis is the sample, beside a `time` dataset, and the data
  goes to disk as it comes. A YAML file next to it lists the datasets, the number of samples, the time between them,
  the Genesis version and the user metadata.
* The explicit FEM solver now supports the `linear_corotated` model, linearized about the rotation of the polar
  decomposition of F. In upstream v1.5.0, this model raises under the explicit solver.
* The implicit FEM solver, and the SAP coupler that runs it, support `Yeoh`, `MooneyRivlin` and `Ogden`. Their energy
  is not quadratic in the positions of a substep, so the solver takes the Hessian of the energy at the start of the
  substep from its analytic eigensystem (Smith et al., 2019): the second derivatives over the singular values of F,
  from central differences of the principal stresses, and the flip and twist eigenvalues of each pair of singular
  values. The negative eigenvalues are set to zero, which keeps the Hessian positive semi-definite where the energy is
  not convex, as the PCG solve and the SAP coupler need. The gradient is the exact stress of the model, so the solve
  balances it at convergence, while the Hessian steers the iterations alone. Where no eigenvalue is clamped, the
  product of this Hessian with a change of F matches the central differences of the stress to a relative 3e-10.

### Models

Every hyperelastic model of this release uses the deformation scaled to a unit volume ratio for its isochoric part,
and the volumetric part 0.5 * k * (J - 1)^2. Under small strains, each model matches linear elasticity of the shear
modulus mu0 and the bulk modulus k = 2 * mu0 * (1 + nu) / (3 * (1 - 2 * nu)). The material sets its Young's modulus to
E = 2 * mu0 * (1 + nu) and its Lame parameters to those of linear elasticity. A user does not set E for these models.

| Model | Energy density W (J/m^3) | Parameters (unit) | mu0 | Validity rules |
|---|---|---|---|---|
| `Yeoh` | c10 e + c20 e^2 + c30 e^3 + 0.5 k (J-1)^2, with e = J^(-2/3) tr(F^T F) - 3 | c10, c20, c30 (Pa), nu | 2 c10 | c10 > 0 |
| `MooneyRivlin` | c10 (I1b - 3) + c01 (I2b - 3) + 0.5 k (J-1)^2 | c10, c01 (Pa), nu | 2 (c10 + c01) | c10 > 0, c01 >= 0 |
| `Ogden` | sum_p (mu_p / alpha_p) (l1^alpha_p + l2^alpha_p + l3^alpha_p - 3) + 0.5 k (J-1)^2 | `mus` = 3 x mu_p (Pa), `alphas` = 3 x alpha_p, nu | 0.5 sum_p mu_p alpha_p | alpha_p != 0, mu_p alpha_p > 0 for every active term (mu_p != 0), mu0 > 0 |

In the table, I1b and I2b are the first two invariants of the right Cauchy-Green tensor scaled to a unit volume ratio,
and l1, l2, l3 are the principal stretches scaled to a unit volume ratio. For every model, -1 < nu < 0.5.

The equations and the parameters match the reference implementation that labels the OpenPhysGraspGen dataset
(`src/openphysgraspgen/constitutive.py`, Official-Space-AI/OpenPhysGraspGen at `8143af5`). The tests check the stress
against its values under uniaxial stretch and simple shear to 5e-6 Pa, the rounding of the ten significant digits of
the reference values (about 1e-10 relative).

Example:

```python
import genesis as gs

gs.init(backend=gs.cpu)
scene = gs.Scene(sim_options=gs.options.SimOptions(dt=1e-2, substeps=10))
scene.add_entity(gs.morphs.Plane())
box = scene.add_entity(
    morph=gs.morphs.Box(size=(0.1, 0.1, 0.1), pos=(0.0, 0.0, 0.07)),
    material=gs.materials.FEM.Ogden(mus=(3e4, 1e3, -1e3), alphas=(1.5, 5.0, -2.0), nu=0.45),
)
scene.build()
scene.step()
sigma = box.get_cauchy_stress()  # (n_elements, 3, 3), Pa, world frame
```

### Comparison with measurements

Treloar's measurements on vulcanised rubber (Transactions of the Faraday Society 40 (1944) 59-70), in uniaxial tension
(24 points, stretch up to 7.6), pure shear (13 points, up to 5.0) and equibiaxial tension (16 points, up to 4.4), as
tabulated by Steinmann, Hossain and Possart (Archive of Applied Mechanics 82 (2012) 1183-1217). Each model is fitted to
the three modes at once under incompressibility, and the parameters Ogden published for the same data (Proceedings of
the Royal Society A 326 (1972) 565-584) are evaluated as given. The table gives the coefficient of determination R^2 of
the nominal stress and its mean relative error.

| Model | Parameters (MPa) | Uniaxial tension | Pure shear | Equibiaxial tension |
|---|---|---|---|---|
| Yeoh, fitted | c10 0.1852, c20 -0.00145, c30 4.0e-5 | 0.994 (10.2%) | 0.996 (4.4%) | 0.937 (13.4%) |
| Mooney-Rivlin, fitted | c10 0.1828, c01 0.00353 | 0.547 (26.2%) | 0.962 (9.2%) | 0.992 (6.6%) |
| Ogden, fitted | mu 0.512, 4.7e-4, -0.0165, alpha 1.45, 5.49, -1.87 | 0.992 (6.5%) | 0.996 (5.0%) | 0.999 (2.3%) |
| Ogden, Ogden (1972) | mu 0.63, 0.0012, -0.01, alpha 1.3, 5.0, -2.0 | 0.977 (7.9%) | 0.997 (8.4%) | 0.997 (4.2%) |

The relative errors are largest at the first point of each mode, whose stress is tabulated with one significant digit.
Mooney-Rivlin misses the stiffening of rubber at large stretches, and Yeoh underestimates the equibiaxial stress: both
are properties of the models, as reported in the literature. For every parameter set and every measured stretch, the
stress that `FEMEntity.get_cauchy_stress` returns at the deformation gradient of the measurement gives the nominal
stress of the closed form to a relative 1.2e-13.

### Limitations

* The implicit FEM solver does not differentiate `Yeoh`, `MooneyRivlin` and `Ogden`: its backward pass takes the
  Hessian of the energy as constant over a substep, so a scene with `requires_grad` that holds one of them raises at
  build. The explicit solver runs such a scene. The implicit solver does not run `stable_neohookean`, as in upstream.
* The SAP coupler solves the motion of the FEM vertices from a quadratic model of their energy about the start of the
  substep, exact for `linear` and `linear_corotated`. For a hyperelastic model, the force balance at rest of an entity
  without contact, whose reference motion includes a fall under gravity over the substep, then differs from the exact
  one by a relative 4e-5 for blocks hanging under their own weight at substeps of 5e-3 s.
* The three new constitutive models are FEM materials. The MPM materials keep the models of Genesis.
* An element of `Yeoh`, `MooneyRivlin` or `Ogden` that turns inside out (J <= 0) gets a NaN stress. Its vertices then
  turn NaN, and the solver reports "NaN detected in FEM states" through its error mechanism. `get_cauchy_stress`
  returns NaN for such an element.
* The explicit solver needs a substep short enough for the stiffness and the element size, as for the other models.
  A nearly incompressible material (nu close to 0.5) has a large bulk modulus and needs a much shorter substep.
* Under the explicit FEM solver, the velocity damping `damping` of `FEMOptions` scales the velocity of the vertices
  each substep after the elastic forces act and before gravity does, as in upstream. A body at rest then carries
  exp(damping * substep) times its weight: 0.6% more for a damping of 30 at substeps of 2e-4 s. The Rayleigh damping
  of the implicit solver vanishes at rest, so that a body there carries its weight alone.
* The gradients of the new models through a differentiable rollout are not validated in this release.
* `DeformableContact` reads the contacts of FEM entities with rigid geoms under the legacy and the SAP couplers. The
  contacts with MPM, SPH and PBD, and the IPC coupler, are left for a later release. The legacy coupler pushes the
  surface vertices alone, so a rigid geom narrower than the spacing of the surface vertices passes between them: the
  mesh of a grasped object is refined (`nobisect=False` and `maxvolume`), as in the example.
* The legacy coupler acts on the velocities of the surface vertices alone, so that a contact holds as stiff as the mass
  of a vertex over the square of the substep, and a vertex that enters a rigid geom stays in it. The sum of the contact
  forces on an entity balances the loads, and the friction follows the Coulomb law, but the local quantities depend on
  the substep. A rigid sphere resting on a FEM block under its own weight sinks 4 to 5 times deeper than the Hertz
  solution with substeps of 1e-3 s, 14% to 40% deeper with 1e-4 s, and 2% to 12% deeper with 1e-5 s, where the contact
  radius and the peak pressure still differ from it by 10% to 80%. The pressure that `DeformableContact` reports
  under the legacy coupler is therefore a measure of where an entity is touched more than of how hard.
* The SAP coupler solves the contacts through a pressure field over a layer of the FEM entity. With substeps of 1e-3 s,
  the same sphere sinks 0.2 to 0.3 mm deeper than the Hertz solution, the pressure in the inner half of the contact
  follows it to 5% to 27%, and the contact spreads 50% wider than the Hertz radius, with 10% to 20% of the force outside
  it. The SAP coupler runs the implicit FEM solver, with every FEM model but `stable_neohookean`.
* A refined mesh has small elements, which need a short substep under the explicit solver. The grasp example uses the
  implicit solver for this reason, with a cube of the Yeoh model.

### Installation

```bash
pip install "genesis-world @ git+https://github.com/Official-Space-AI/genesis-world@v1.0.0-spaceai"
```

Or, for development:

```bash
git clone -b spaceai/v1.0 https://github.com/Official-Space-AI/genesis-world.git
cd genesis-world
pip install -e ".[dev]"
```

The `GraspDataFile` recorder needs the extra `grasp`:

```bash
pip install "genesis-world[grasp] @ git+https://github.com/Official-Space-AI/genesis-world@v1.0.0-spaceai"
```

### Examples

* `examples/deformable/hyperelastic_materials.py`: a cube of each of the three models rests on the ground, and the
  script prints its height, its mean vertical stress against the static balance -rho * g * z_c, and its largest von
  Mises stress.
* `examples/sensors/grasp_data_franka.py`: a Franka arm grasps and lifts a soft rubber cube of the Yeoh model, under
  the implicit FEM solver, while `GraspDataFile` records at
  20 Hz the RGB, depth and segmentation images of a camera, the positions, stress, von Mises stress and deformation
  gradient of the cube, the reading of `DeformableContact` and the joint positions of the arm.

### Modified files

Under section 4(b) of the Apache License 2.0, each file this fork changes carries a notice at its top.

* `genesis/engine/materials/FEM/hyperelastic.py` (new)
* `genesis/engine/materials/FEM/elastic.py`
* `genesis/engine/materials/FEM/__init__.py`
* `genesis/engine/solvers/fem_solver.py`
* `genesis/engine/entities/fem_entity.py`
* `genesis/engine/solvers/mpm_solver.py`
* `genesis/engine/entities/mpm_entity.py`
* `genesis/utils/geom.py`
* `genesis/engine/couplers/legacy_coupler.py`
* `genesis/engine/couplers/sap_coupler.py`
* `genesis/engine/sensors/deformable_contact.py` (new)
* `genesis/engine/sensors/__init__.py`
* `genesis/options/sensors/options.py`
* `genesis/recorders/file_writers.py`
* `genesis/options/recorders.py`
* `genesis/version.py`
* `pyproject.toml`
* `examples/deformable/hyperelastic_materials.py` (new)
* `examples/sensors/grasp_data_franka.py` (new)
* `tests/deformable/test_fem.py`
* `tests/particles/test_mpm.py`
* `tests/sensors/test_contact.py`
* `tests/sensors/test_api.py`
* `tests/core/test_recorders.py`
* `tests/test_examples.py`
* `SPACEAI_RELEASE_NOTES.md` (new)
* `spaceai_docs/` (new): the documentation of the fork, in English and Korean
* `.github/workflows/spaceai_*.yml` and `.github/workflows/scripts/spaceai_*` (new): the checks of the fork

### Tests

New tests:

* `test_hyperelastic_material_parameters`: derived mu0, k, E and Lame parameters, and refusal of invalid parameters.
* `test_cauchy_stress` (FEM): zero stress at rest, the reference values of the three new models, the closed forms of
  the other models, the von Mises stress, the deformation gradient, agreement with linear elasticity under small
  strains, and rotation invariance. It runs with and without parallel environments, and under the implicit solver for
  every model but `stable_neohookean`.
* `test_cauchy_stress` (MPM): the active stress of a muscle at rest, and the stress of the particles inside a cube given
  a uniform velocity gradient, an expansion by 15% in volume and a shear with a rotation, against the closed form of
  each material at the deformation gradient the gradient yields, and that deformation gradient.
* `test_hyperelastic_stress_is_energy_gradient`: P against the finite differences of the energy, at a generic
  deformation and at one with two equal stretches.
* `test_explicit_models_rest_on_ground`: a cube of each FEM model falls on the ground and comes to rest. The
  test checks no penetration, rest, and the static balance of the mean vertical stress, -rho * g * z_c.
* `test_implicit_hyperelastic_models`, under the legacy and the SAP couplers: a block of each of the three models hangs
  from its clamped top face under the implicit solver, stretched by 9% to 15% under its own weight. At rest, the
  volume integral of the vertical stress of the model balances the moment of the weights of the free vertices about
  the clamped face, which holds for the exact stress alone.
* `test_deformable_vertices_force` (`tests/sensors/test_contact.py`), under the legacy and the SAP couplers: a FEM cube
  resting on the ground, whose surface vertices of the base alone read a force, whose normal forces carry its weight
  and whose pressure is its weight over its base, then, under the SAP coupler, a rigid plate resting on it, whose
  weight its top vertices carry, then sliding, where the vertices in contact take the Coulomb friction against the
  motion with a slip ratio of 1. It runs with and without parallel environments.
* `test_legacy_coupler_rigid_fem_reaction` (`tests/deformable/test_fem.py`): a FEM cube resting on a rigid table loads
  it with its full weight.
* `test_grasp_data_writer` (`tests/core/test_recorders.py`): camera images, positions and an IMU reading recorded
  together, the time of each sample, the last sample against the state the run ends at, and the YAML description.

The tests pass on the CPU backend and on the CUDA backend (NVIDIA RTX PRO 6000 Blackwell), together with the existing
tests of the sensors, FEM, MPM, coupling, gradient and recorder suites: 250 tests on each backend, 5 of them skipped for
the ray tracer, which is not installed. They pass on the CUDA backend in debug mode too. The two examples run as tests
too. Each bound is set at 1.5 to 5 times the worst value
measured over both backends. The two backends agree to rounding: a cube resting on the ground gives the same mean
vertical stress in double precision to a relative 1e-10.

Where the tests run: the workflow "SpaceAI checks" runs ruff, mypy on the modules of the fork, the CPU tests and the
bills of materials on GitHub-hosted runners at every push. The workflow "SpaceAI GPU" needs a self-hosted GPU runner,
which is not attached to this repository, so it reports "skipped" at every push. The CUDA runs above were made by hand
with `.github/workflows/scripts/spaceai_gpu_suite.sh`, the script that workflow runs.
