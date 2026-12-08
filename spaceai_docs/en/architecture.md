# Architecture

The fork extends Genesis at five points: the FEM materials, the getters of the FEM and MPM entities, the couplers, the
sensors and the recorders. The rest of Genesis is unchanged, and a scene that uses none of the additions runs as on
upstream Genesis v1.5.0.

## Data flow of a grasp recording

```text
 materials             solvers                    couplers                     sensors / recorders
 ---------             -------                    --------                     -------------------
 FEM.Yeoh       -->  FEM solver (explicit)  -->  legacy coupler  --+-->  DeformableContact  --+
 FEM.MooneyRivlin    FEM solver (implicit)       SAP coupler    --+                          |
 FEM.Ogden                                                                                    +-->  GraspDataFile
 FEM.Elastic                    FEMEntity.get_cauchy_stress / get_von_mises_stress /        --+     (HDF5 + YAML)
                                get_deformation_gradient                                      |
 MPM materials  -->  MPM solver  -->  MPMEntity.get_cauchy_stress / ...                     --+
                                                    cameras (RGB, depth, segmentation)      --+
```

1. A material sets the constitutive model of an entity. The solver advances the vertex positions with it.
2. The coupler resolves the contacts of the FEM entities with the rigid geoms at each substep and records, per vertex,
   the momentum each contact gives.
3. The getters compute the stress and the deformation gradient from the current positions, at any time.
4. The `DeformableContact` sensor turns the momentum of the step into a force, a normal force, a pressure and a slip
   ratio per FEM vertex or MPM particle, and the `DeformableContactForce` sensor into the force on a rigid link, such
   as a finger.
5. The `GraspDataFile` recorder samples a user function returning a dict of arrays, writes it to HDF5 on a timeline and
   describes it in a YAML file.

## Components

### Hyperelastic FEM materials

`gs.materials.FEM.Yeoh`, `gs.materials.FEM.MooneyRivlin` and `gs.materials.FEM.Ogden` live in
`genesis/engine/materials/FEM/hyperelastic.py`. Each one takes its own coefficients and a Poisson ratio, and derives
the small-strain shear modulus mu0, the bulk modulus and the Young's modulus from them. The solver selects the model
through the `FEMModel` enumeration, with a stress function and an energy function per model in
`genesis/engine/solvers/fem_solver.py`.

The explicit FEM solver runs every model. The implicit solver runs `linear` and `linear_corotated`, whose energy is
quadratic in the positions of a substep, and the three hyperelastic models with the Hessian of their energy at the start
of the substep, its negative eigenvalues set to zero. It does not run `stable_neohookean`, as in Genesis.

### Stress and deformation getters

`FEMEntity.get_cauchy_stress`, `get_von_mises_stress` and `get_deformation_gradient` compute their result from the
current vertex positions, whichever solver runs. `MPMEntity` has the same three getters, computed from the deformation
gradient of the particles. `genesis.utils.geom.von_mises_stress` computes the von Mises stress of any stress tensor.

### Per-vertex contacts in the couplers

Both couplers that handle FEM-rigid contacts record the momentum each contact gives each FEM vertex over the step, and
return it through `get_fem_verts_contact`:

| Coupler | How it resolves a contact | What the recorded force is good for |
|---|---|---|
| Legacy (default) | It stops the surface vertices at the surface of the rigid geoms within a substep. | The total force and the friction. The pressure depends on the substep and on the mesh. |
| SAP | It solves the contacts together with the elasticity of the entity, from pressure fields of the bodies. | The total force, the friction and the distribution of the pressure. It needs the implicit FEM solver. |

The legacy coupler also applies to the rigid links the opposite of the momentum the FEM vertices gain, so that a FEM
object loads a rigid table or gripper with its full weight.

### DeformableContact sensor

`genesis/engine/sensors/deformable_contact.py` reads `get_fem_verts_contact` of the coupler of the scene and returns,
for each vertex of one FEM entity, the force, the normal force, the pressure and the slip ratio. The pressure is the
normal force over a third of the area of the incident surface triangles whose vertices are all in contact.

For a MPM entity, it reads `get_mpm_particles_contact` of the legacy coupler instead. The coupler records the momentum
the rigid geoms give each cell of the MPM grid, and splits it among the particles of the cell in proportion to the mass
each brings to the cell, so that the forces on the particles sum to the momentum of the cells. The pressure is the
normal stress of the particle along the normal of the contact.

### DeformableContactForce sensor

The `DeformableContactForce` sensor, in the same file, returns the force the FEM and MPM entities exert on one rigid
link, in the local frame of the link. The legacy coupler adds the momentum of every contact of a FEM vertex or a cell
of the MPM grid with a rigid link to exact sums per link, whose result is the same whatever the order of the threads,
and `get_links_deformable_force` returns their total over the step divided by the step. The force on a link is then
the exact opposite of the forces that the `DeformableContact` sensors read from it.

### GraspDataFile recorder

`gs.recorders.GraspDataFile` in `genesis/recorders/file_writers.py` writes each sample of a recorder to an HDF5 file,
one dataset per array, beside a `time` dataset. It needs the optional extra `grasp` (h5py and PyYAML).

## Files

Every file the fork changes carries a notice on its first line. The list is in the release notes,
`SPACEAI_RELEASE_NOTES.md`, section "Modified files".
