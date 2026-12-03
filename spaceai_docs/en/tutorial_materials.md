# Tutorial: hyperelastic materials and their stress

This tutorial puts a rubber cube of each hyperelastic model on the ground, reads its stress and checks it against the
static balance. The full script is `examples/deformable/hyperelastic_materials.py`.

## 1. Choose a model and its coefficients

The three models take the coefficients of their strain energy and a Poisson ratio `nu`. The material derives the
small-strain shear modulus mu0 from the coefficients and sets the Young's modulus to `E = 2 * mu0 * (1 + nu)`, so a
user never sets `E` for them.

| Model | Coefficients | Small-strain shear modulus mu0 |
|---|---|---|
| `gs.materials.FEM.Yeoh` | `c10`, `c20`, `c30` (Pa) | 2 c10 |
| `gs.materials.FEM.MooneyRivlin` | `c10`, `c01` (Pa) | 2 (c10 + c01) |
| `gs.materials.FEM.Ogden` | `mus` (3 values, Pa), `alphas` (3 values) | 0.5 sum mu_p alpha_p |

The three materials below share mu0 = 40 kPa, so they behave alike under small strains and differ at large ones:

```python
materials = {
    "Yeoh": gs.materials.FEM.Yeoh(c10=2e4, c20=-1e3, c30=1e2, nu=0.3, rho=1000.0),
    "Mooney-Rivlin": gs.materials.FEM.MooneyRivlin(c10=1.5e4, c01=5e3, nu=0.3, rho=1000.0),
    "Ogden": gs.materials.FEM.Ogden(mus=(3.7e4, 1e3, -1e3), alphas=(2.0, 4.0, -2.0), nu=0.3, rho=1000.0),
}
```

Coefficients fitted to measurements of a real material go in the same way. The validation page lists the coefficients
of each model fitted to Treloar's measurements on rubber.

## 2. Build the scene with the explicit FEM solver

The explicit FEM solver, the default one, runs the three models. Its substep must stay short for the stiffness and the
size of the elements:

```python
import genesis as gs

gs.init(backend=gs.cpu, precision="64")
scene = gs.Scene(
    sim_options=gs.options.SimOptions(dt=1e-2, substeps=10, gravity=(0.0, 0.0, -9.81)),
    fem_options=gs.options.FEMOptions(damping=20.0),
)
scene.add_entity(gs.morphs.Plane())
cubes = {
    name: scene.add_entity(
        morph=gs.morphs.Box(size=(0.1, 0.1, 0.1), pos=(0.3 * i, 0.0, 0.07)),
        material=material,
    )
    for i, (name, material) in enumerate(materials.items())
}
scene.build()
for _ in range(60):
    scene.step()
```

## 3. Read the stress

Each getter returns one value per element, computed from the current vertex positions:

```python
cube = cubes["Ogden"]
sigma = cube.get_cauchy_stress()  # (n_elements, 3, 3), Pa, world frame
von_mises = cube.get_von_mises_stress()  # (n_elements,), Pa
F = cube.get_deformation_gradient()  # (n_elements, 3, 3)
```

A scene with parallel environments adds the environment as the first axis. `elements_idx_local` and `envs_idx` select
a subset.

## 4. Check the result against the static balance

At rest, the volume average of the vertical stress balances the weight above the ground, `-rho * g * z_c` for the
height `z_c` of the center of mass:

```python
verts_pos = cube.get_verts_pos()
elements_pos = verts_pos[cube.get_el2v()]
elements_vol = (elements_pos[:, :3] - elements_pos[:, 3:]).det().abs() / 6.0
com_z = (elements_pos.mean(dim=-2)[:, 2] * elements_vol).sum() / elements_vol.sum()
sigma_zz_mean = (cube.get_cauchy_stress()[:, 2, 2] * elements_vol).sum() / elements_vol.sum()
print(sigma_zz_mean, -1000.0 * 9.81 * com_z)
```

The two numbers agree for each model. Running the example prints this comparison with the height and the largest von
Mises stress of each cube:

```bash
python examples/deformable/hyperelastic_materials.py
```

## Limits

* The implicit FEM solver, and the SAP coupler with it, steps the three models with the Hessian of their energy at the
  start of each substep, its negative eigenvalues set to zero. The solve balances the exact stress of the model, while
  the clamped Hessian steers its iterations alone. The implicit solver does not differentiate the three models: a scene
  with `requires_grad` takes the explicit solver.
* An element that turns inside out gets a NaN stress, and the solver reports it through its error mechanism.
* A nearly incompressible material (nu close to 0.5) needs a much shorter substep under the explicit solver.
* Under the explicit solver, the velocity damping `damping` scales the elastic forces of each substep but not gravity,
  so that a body at rest carries exp(damping * substep) times its weight, 0.6% more for a damping of 30 at substeps of
  2e-4 s.
