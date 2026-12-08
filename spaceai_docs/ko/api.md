# API 참조

fork가 더한 클래스와 함수입니다. 설명은 코드의 docstring(영어)을 그대로 보여 줍니다.

## 초탄성 FEM 재료

```{eval-rst}
.. autoclass:: genesis.engine.materials.FEM.hyperelastic.Yeoh
   :members: mu0
   :no-index:
.. autoclass:: genesis.engine.materials.FEM.hyperelastic.MooneyRivlin
   :members: mu0
   :no-index:
.. autoclass:: genesis.engine.materials.FEM.hyperelastic.Ogden
   :members: mu0
   :no-index:
```

## 응력과 변형 getter

```{eval-rst}
.. automethod:: genesis.engine.entities.fem_entity.FEMEntity.get_cauchy_stress
   :no-index:
.. automethod:: genesis.engine.entities.fem_entity.FEMEntity.get_von_mises_stress
   :no-index:
.. automethod:: genesis.engine.entities.fem_entity.FEMEntity.get_deformation_gradient
   :no-index:
.. automethod:: genesis.engine.entities.mpm_entity.MPMEntity.get_cauchy_stress
   :no-index:
.. automethod:: genesis.engine.entities.mpm_entity.MPMEntity.get_von_mises_stress
   :no-index:
.. automethod:: genesis.engine.entities.mpm_entity.MPMEntity.get_deformation_gradient
   :no-index:
.. autofunction:: genesis.utils.geom.von_mises_stress
   :no-index:
```

## 접촉 센서

```{eval-rst}
.. autoclass:: genesis.options.sensors.options.DeformableContact
   :no-index:
.. autoclass:: genesis.engine.sensors.deformable_contact.DeformableContactReturnType
   :members:
   :no-index:
.. automethod:: genesis.engine.couplers.legacy_coupler.LegacyCoupler.get_fem_verts_contact
   :no-index:
.. automethod:: genesis.engine.couplers.legacy_coupler.LegacyCoupler.get_mpm_particles_contact
   :no-index:
.. autoclass:: genesis.options.sensors.options.DeformableContactForce
   :no-index:
.. automethod:: genesis.engine.couplers.legacy_coupler.LegacyCoupler.get_links_deformable_force
   :no-index:
.. automethod:: genesis.engine.couplers.sap_coupler.SAPCoupler.get_fem_verts_contact
   :no-index:
```

## 쥐기 데이터 레코더

```{eval-rst}
.. autoclass:: genesis.options.recorders.GraspDataFile
   :no-index:
```
