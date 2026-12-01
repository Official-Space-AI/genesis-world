# SpaceAI fork of Genesis: release notes

## v1.0.0-spaceai

This fork adds three constitutive models to the FEM solver of Genesis, Yeoh, Ogden and Mooney-Rivlin, and getters of
the Cauchy stress and of the von Mises stress of the FEM elements and of the MPM particles.

The three models are the basic implementation of the open-source layer. The models Genesis already had (`linear`,
`linear_corotated`, `stable_neohookean` for FEM, `corotation`, `neohooken` and the plastic materials for MPM) are
unchanged.

### Base

* Upstream: [Genesis-Embodied-AI/genesis-world](https://github.com/Genesis-Embodied-AI/genesis-world), release
  `v1.5.0`, commit `4a8ee4bbf8b19020ec4073fa01769d3d02f7d9ac` (2026-11-23).
* Branch: `spaceai/v1.0`. Tag: `v1.0.0-spaceai`.
* Package version: `1.5.0+spaceai.1.0.0`, which `gs.__version__` reports. The local label `spaceai.1.0.0` tells the fork
  from upstream `1.5.0`; to a version requirement, such as `genesis-world==1.5.0`, both are the same version.
* Dependencies: unchanged from upstream v1.5.0.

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
* The explicit FEM solver now supports the `linear_corotated` model, linearized about the rotation of the polar
  decomposition of F. In upstream v1.5.0, this model raises under the explicit solver.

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

### Limitations

* Only the explicit FEM solver supports `Yeoh`, `MooneyRivlin` and `Ogden`. The implicit solver raises when it compiles
  a scene that holds one of them, as it does for `stable_neohookean`. The implicit solver, its line search and its
  backward pass assume an energy quadratic in the end positions of a substep, which a hyperelastic model breaks.
* The three new constitutive models are FEM materials. The MPM materials keep the models of Genesis.
* An element of `Yeoh`, `MooneyRivlin` or `Ogden` that turns inside out (J <= 0) gets a NaN stress. Its vertices then
  turn NaN, and the solver reports "NaN detected in FEM states" through its error mechanism. `get_cauchy_stress`
  returns NaN for such an element.
* The explicit solver needs a substep short enough for the stiffness and the element size, as for the other models.
  A nearly incompressible material (nu close to 0.5) has a large bulk modulus and needs a much shorter substep.
* The gradients of the new models through a differentiable rollout are not validated in this release.

### Correspondence with the project plan

* The project plan describes the kernels as Taichi kernels. Genesis v1.5.0 writes its kernels in Quadrants, a kernel
  language derived from Taichi, and so do the three models.
* The project plan describes new material classes following the `update_stress` and `update_F_S_Jp` pattern. In
  Genesis v1.5.0 this pattern belongs to the MPM materials. The FEM materials select their model through the `FEMModel`
  enumeration and a stress function and an energy function per model, which the three models follow.
* The Ogden model has three terms, the number the reference implementation of the dataset labels uses.
* The Mooney-Rivlin parameters C1 and C2 of the project plan are `c10` and `c01`.
* The project plan names the stress getter `get_cauchy_stress()`, which both FEM and MPM entities provide.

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
* `genesis/version.py`
* `pyproject.toml`
* `tests/deformable/test_fem.py`
* `tests/particles/test_mpm.py`
* `SPACEAI_RELEASE_NOTES.md` (new)

### Tests

New tests in `tests/deformable/test_fem.py` and `tests/particles/test_mpm.py`:

* `test_hyperelastic_material_parameters`: derived mu0, k, E and Lame parameters, and refusal of invalid parameters.
* `test_cauchy_stress` (FEM): zero stress at rest, the reference values of the three new models, the closed forms of
  the other models, the von Mises stress, agreement with linear elasticity under small strains, and rotation
  invariance. It runs with and without parallel environments, and under the implicit solver for the models it supports.
* `test_cauchy_stress` (MPM): the active stress of a muscle at rest, and the stress of the particles inside a cube given
  a uniform velocity gradient, an expansion by 15% in volume and a shear with a rotation, against the closed form of
  each material at the deformation gradient the gradient yields.
* `test_hyperelastic_stress_is_energy_gradient`: P against the finite differences of the energy, at a generic
  deformation and at one with two equal stretches.
* `test_explicit_models_rest_on_ground`: a cube of each FEM model falls on the ground and comes to rest. The
  test checks no penetration, rest, and the static balance of the mean vertical stress, -rho * g * z_c.

The tests pass on the CPU backend and on the CUDA backend (NVIDIA RTX PRO 6000 Blackwell), together with the existing
FEM, muscle, gradient and coupling tests that build FEM entities (75 tests on CUDA). Each bound is set at 1.5 to 5 times
the worst value measured over both backends. The two backends agree to rounding: a cube resting on the ground gives the
same mean vertical stress in double precision to a relative 1e-10.
