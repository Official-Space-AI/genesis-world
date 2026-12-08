# Tutorial: recording a grasp with its physical ground truth

This tutorial records a Franka arm grasping and lifting a soft cube. Each sample holds the images of a camera and the
stress, deformation and contact forces of the cube on one timeline. The full script is
`examples/sensors/grasp_data_franka.py`.

Install the optional dependencies of the recorder first:

```bash
pip install -e ".[grasp]"
```

## 1. A soft object that rigid fingers can grip

Rigid geoms push the surface vertices of a FEM entity, so the surface of the object is refined until the fingers meet
several vertices. A refined mesh has small elements, which the implicit FEM solver handles at a usual time step:

```python
scene = gs.Scene(
    sim_options=gs.options.SimOptions(dt=1e-2, substeps=10),
    fem_options=gs.options.FEMOptions(use_implicit_solver=True),
)
scene.add_entity(gs.morphs.Plane())
cube = scene.add_entity(
    morph=gs.morphs.Box(size=(0.05, 0.05, 0.05), pos=(0.65, 0.0, 0.025), nobisect=False, maxvolume=2e-6),
    material=gs.materials.FEM.Yeoh(c10=1.7e4, c20=-5e2, c30=1e2, nu=0.45, rho=1000.0),
)
franka = scene.add_entity(
    morph=gs.morphs.MJCF(file="xml/franka_emika_panda/panda.xml"),
    material=gs.materials.Rigid(coup_friction=1.0),
)
```

## 2. The contact sensor

`gs.sensors.DeformableContact` reads, for each vertex of one FEM entity, the force the rigid geoms exert on it,
averaged over the step:

```python
contact = scene.add_sensor(gs.sensors.DeformableContact(entity_idx=cube.idx))
```

`contact.read()` returns four tensors, one value per vertex in the order of the vertices of the entity:

| Field | Unit | Meaning |
|---|---|---|
| `force` | N | Force of the rigid geoms on the vertex, world frame |
| `normal_force` | N | Its part along the normals of the contacts |
| `pressure` | Pa | Normal force over a third of the area of the incident surface triangles in contact |
| `slip_ratio` | - | Tangential force over the largest one the friction bears: 0 sticking, 1 sliding |

## 3. The recorder

`gs.recorders.GraspDataFile` samples a function returning a dict of arrays. Nested dicts become HDF5 groups, and a
named tuple such as the reading of a sensor counts as a dict of its fields:

```python
camera = scene.add_camera(res=(320, 240), pos=(1.0, -0.6, 0.5), lookat=(0.65, 0.0, 0.05), fov=40, GUI=False)
scene.add_recorder(
    data_func=lambda: {
        "camera": dict(zip(("rgb", "depth", "segmentation"), camera.render(rgb=True, depth=True, segmentation=True))),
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
        filename="out/grasp_data.h5",
        hz=20.0,
        metadata={"object": "cube, 0.05 m", "material": {"model": "yeoh", "c10": 1.7e4, "nu": 0.45}},
    ),
)
scene.build()
```

The recorder writes the samples as they come and closes the file at `scene.stop_recording()`. Next to
`out/grasp_data.h5`, `out/grasp_data.yaml` lists every dataset with its shape and dtype, the number of samples, the time
between them, the Genesis version and the metadata.

## 4. Run the grasp and read the file

The example closes the fingers 2.5 mm into each side of the cube, then lifts it:

```bash
python examples/sensors/grasp_data_franka.py --gpu
```

```python
import h5py

with h5py.File("out/grasp_data.h5") as f:
    t = f["time"][:]
    grip_force = f["cube/contact/normal_force"][:].sum(axis=-1)
    rgb = f["camera/rgb"][-1]
```

## 5. Choosing the coupler

The coupler resolves the contacts, and its choice sets what the pressure of the sensor is good for:

* The legacy coupler, the default one, gets the total force and the friction right. It stops the vertices at the
  surface of the geoms within a substep, so that the pressure around each vertex depends on the substep and on the
  mesh: it tells where the object is touched more than how hard.
* The SAP coupler resolves the contacts with the elasticity of the object, which gives the distribution of the
  pressure. It needs the implicit FEM solver, which runs every FEM model but `stable_neohookean`:

```python
scene = gs.Scene(
    sim_options=gs.options.SimOptions(dt=1e-2, substeps=10),
    fem_options=gs.options.FEMOptions(use_implicit_solver=True),
    coupler_options=gs.options.SAPCouplerOptions(),
)
```

Under the SAP coupler, the friction coefficient of a contact with the ground is the `friction_mu` of the FEM material,
and the ground counts as a rigid geom for the sensor. The validation page compares both couplers with the Hertz
solution of a sphere pressed into a block.

## 6. Soft food as a MPM entity

Under the legacy coupler, the same sensor reads the particles of a MPM entity, for a soft body such as tofu, or dough
that keeps the dents of the fingers:

```python
tofu = scene.add_entity(
    morph=gs.morphs.Box(size=(0.04, 0.04, 0.04), pos=(0.65, 0.0, 0.02)),
    material=gs.materials.MPM.Elastic(E=3e4, nu=0.3, rho=1050.0),
)
contact = scene.add_sensor(gs.sensors.DeformableContact(entity_idx=tofu.idx))
```

`contact.read()` returns the same four tensors, one value per particle. The forces on the particles sum to the force
the fingers exert on the body, and the pressure is the normal stress of each particle in contact. The force on a single
particle depends on the grid of the MPM solver, so sum it over a region rather than read it alone. The example
`examples/sensors/mpm_contact_franka.py` lifts a block of tofu or dough with a Franka arm.

To read the force of the body on each finger, the quantity a force sensor in the finger of a real gripper measures, add
a `DeformableContactForce` sensor to each finger link:

```python
left_finger = scene.add_sensor(
    gs.sensors.DeformableContactForce(
        entity_idx=franka.idx,
        link_idx_local=franka.get_link("left_finger").idx_local,
    )
)
```

`left_finger.read()` returns the force of every FEM and MPM entity on the finger, in N in the frame of the finger. It
does not depend on the grid, since it sums the whole contact of the finger.
