# Validation

The fork is checked at four levels: the unit tests, the constitutive models against an independent closed-form
implementation, the fitted models against rubber measurements, and the contact forces against the Hertz solution.

## Unit tests

The tests of the fork run with the existing tests of the sensors, FEM, MPM, coupling and gradient suites, on the CPU
backend and on the CUDA backend. Each bound is set at 1.5 to 5 times the worst value measured over both backends. The
release notes list the tests and what each checks.

The CPU job of the SpaceAI checks runs the tests of the fork under coverage and reports, in its summary, the share of
the Python statements the fork adds or changes in `genesis/` that they run, against the upstream commit the fork is
based on. The job fails below 90%. The bodies of the Quadrants kernels are compiled, so they are left out of the count,
and the tests check their results instead.

| Capability | Test | Checked against |
|---|---|---|
| Parameters of the hyperelastic models | `test_hyperelastic_material_parameters` | closed forms of mu0, k, E |
| Stress of the FEM models | `test_cauchy_stress` (FEM) | closed forms, small-strain linear elasticity, rotation |
| Stress of the MPM materials | `test_cauchy_stress` (MPM) | closed forms at the deformation gradient |
| Stress as gradient of the energy | `test_hyperelastic_stress_is_energy_gradient` | finite differences of the energy |
| Dynamics of the new models | `test_explicit_models_rest_on_ground` | static balance, -rho * g * z_c |
| New models under the implicit solver and SAP | `test_implicit_hyperelastic_models` | static balance of a hanging block |
| Contact sensor, legacy and SAP couplers | `test_deformable_vertices_force` | weight, pressure, Coulomb friction |
| Contact sensor, MPM particles | `test_deformable_particles_force` | momentum balance, base stress, Coulomb friction |
| Contact force on a rigid link | `test_deformable_link_force` | opposite of the forces on the FEM and MPM points, link frame |
| Reaction on a rigid table | `test_legacy_coupler_rigid_fem_reaction` | weight of the FEM entity |
| Grasp data recorder | `test_grasp_data_writer` | recorded samples against the state |

## Constitutive models

The stress of the six FEM models is compared with an independent closed-form implementation of the same strain energy,
at a uniaxial stretch, a compression, a simple shear and a generic deformation gradient, in double precision.

| Quantity | Worst relative difference, CPU | Worst relative difference, GPU |
|---|---|---|
| Cauchy stress, 24 cases | 1.1e-14 | 2.4e-14 |
| First Piola-Kirchhoff stress against finite differences of the energy | 1.3e-9 of mu0 | 1.2e-9 of mu0 |

An inverted element (J <= 0) gives NaN stress and energy for the three hyperelastic models, which the solver reports.

The implicit solver takes the Hessian of the three models from its analytic eigensystem. Where no eigenvalue is
clamped, its product with a change of F matches the central differences of the stress to a relative 3.3e-10. A block of
each model hanging from its clamped top face, stretched by 9% to 15% under its own weight, comes to rest with the volume
integral of its vertical stress balancing the moment of the weights of its free vertices:

| Solver and coupler | Relative error of the balance | Largest distance to the rest shape of the first row |
|---|---|---|
| implicit, legacy coupler | 4e-8 to 2.6e-6 | - |
| implicit, SAP coupler | 1.9e-5 to 4.4e-5 | 0.6 um |
| explicit, legacy coupler, damping 30 | 6.0e-3 | 62 to 104 um |

The explicit solver damps the elastic forces of each substep and not gravity, so that its rest carries
exp(damping * substep) times the weight, 1.006018 here, as the error shows to its last digit.

## Fit to rubber measurements

Each model is fitted to the classic measurements of Treloar on vulcanized rubber in uniaxial tension (UT, 24 points),
pure shear (PS, 13 points) and equibiaxial tension (ET, 16 points). The stress Genesis computes at the fitted
parameters matches the closed form to a relative 1.2e-13. The table gives the coefficient of determination R2 and the
mean relative error of the fit in each mode.

| Model | UT R2 | PS R2 | ET R2 | UT mean error | PS mean error | ET mean error |
|---|---|---|---|---|---|---|
| Yeoh | 0.994 | 0.996 | 0.937 | 10.2% | 4.4% | 13.4% |
| Mooney-Rivlin | 0.547 | 0.962 | 0.992 | 26.2% | 9.2% | 6.6% |
| Ogden (3 terms) | 0.992 | 0.996 | 0.999 | 6.5% | 5.0% | 2.3% |

The three-term Ogden model follows the three modes, the Yeoh model the tension modes up to large stretches, and the
Mooney-Rivlin model the small stretches alone, as known for these models. The fitted parameters, in MPa:

| Model | Parameters |
|---|---|
| Yeoh | c10 = 0.1852, c20 = -0.001449, c30 = 3.973e-05 |
| Mooney-Rivlin | c10 = 0.1828, c01 = 0.003526 |
| Ogden | mu = (0.5118, 0.000473, -0.01649), alpha = (1.453, 5.493, -1.874) |

## Contact forces against the Hertz solution

A rigid sphere of radius 50 mm rests under its own weight on a FEM block (`linear_corotated`, E = 100 kPa, nu = 0.3),
meshed finely under the sphere. Three masses give Hertz depths of 1, 2 and 3 mm. Once the
sphere is at rest, the `DeformableContact` sensor of the block gives the contact radius, the total force and the
pressure in each ring around the axis, compared with the Hertz solution of a rigid sphere on an elastic half-space.
Each row gives the three loads in order, and a dash marks a run that recorded the normal force alone.

| Coupler, substep, mesh | Vertical force against the weight | Depth beyond Hertz | Contact radius | Pressure, r < a/2 | Force beyond a |
|---|---|---|---|---|---|
| SAP, 1e-3 s, 0.75 mm | < 0.01% | 0.29, 0.26, 0.23 mm | +48%, +49%, +51% | -27%, -5%, -8% | 19%, 12%, 19% |
| SAP, 1e-3 s, 1.5 mm | - | 0.27, 0.24, 0.20 mm | +27%, +79%, +58% | +18%, -26%, -12% | 10%, 35%, 19% |
| legacy, 1e-3 s, 1.5 mm | < 1.4% | 3.95, 7.05, 8.42 mm | +255%, +180%, +158% | -94%, -87%, -88% | 60%, 64%, 56% |
| legacy, 1e-4 s, 1.5 mm | - | 0.40, 0.48, 0.53 mm | +133%, +94%, +46% | -73%, -45%, -23% | 58%, 38%, 15% |
| legacy, 1e-5 s, 1.5 mm | < 2.6% | 0.10, 0.06, 0.06 mm | +90%, +64%, +21% | -81%, -31%, +2% | 60%, 38%, 4% |

```{image} hertz_profile.png
:alt: Radial pressure profile under the heaviest sphere for both couplers and the Hertz solution
:width: 640px
```

Both couplers carry the load: the vertical force the sensor reads balances the weight of the sphere. The SAP coupler
gives the pressure distribution at a substep of 1e-3 s: the pressure in the inner half of the contact follows the
Hertz solution to 5% to 27%, and the contact spreads 50% wider than the Hertz radius, with 10% to 20% of the force
outside it, because the contact acts through a pressure field over a layer of the block. The depth exceeds the Hertz
depth by 0.2 to 0.3 mm. The legacy coupler stops the vertices at the surface of the sphere within each substep, so its
depth and pressure converge only as the substep shrinks. At 1e-3 s, its pressure tells where the block is touched
rather than how hard.
