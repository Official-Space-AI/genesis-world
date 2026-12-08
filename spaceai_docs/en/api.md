# API reference

The classes and functions the fork adds, with the docstrings of the code.

## Hyperelastic FEM materials

```{eval-rst}
.. autoclass:: genesis.engine.materials.FEM.hyperelastic.Yeoh
   :members: mu0
.. autoclass:: genesis.engine.materials.FEM.hyperelastic.MooneyRivlin
   :members: mu0
.. autoclass:: genesis.engine.materials.FEM.hyperelastic.Ogden
   :members: mu0
```

## Stress and deformation getters

```{eval-rst}
.. automethod:: genesis.engine.entities.fem_entity.FEMEntity.get_cauchy_stress
.. automethod:: genesis.engine.entities.fem_entity.FEMEntity.get_von_mises_stress
.. automethod:: genesis.engine.entities.fem_entity.FEMEntity.get_deformation_gradient
.. automethod:: genesis.engine.entities.mpm_entity.MPMEntity.get_cauchy_stress
.. automethod:: genesis.engine.entities.mpm_entity.MPMEntity.get_von_mises_stress
.. automethod:: genesis.engine.entities.mpm_entity.MPMEntity.get_deformation_gradient
.. autofunction:: genesis.utils.geom.von_mises_stress
```

## Contact sensor

```{eval-rst}
.. autoclass:: genesis.options.sensors.options.DeformableContact
.. autoclass:: genesis.engine.sensors.deformable_contact.DeformableContactReturnType
   :members:
.. automethod:: genesis.engine.couplers.legacy_coupler.LegacyCoupler.get_fem_verts_contact
.. automethod:: genesis.engine.couplers.legacy_coupler.LegacyCoupler.get_mpm_particles_contact
.. autoclass:: genesis.options.sensors.options.DeformableContactForce
.. automethod:: genesis.engine.couplers.legacy_coupler.LegacyCoupler.get_links_deformable_force
.. automethod:: genesis.engine.couplers.sap_coupler.SAPCoupler.get_fem_verts_contact
```

## Grasp data recorder

```{eval-rst}
.. autoclass:: genesis.options.recorders.GraspDataFile
```
