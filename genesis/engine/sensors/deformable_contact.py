# SPDX-FileCopyrightText: Copyright (c) 2026 SpaceAI
# SPDX-License-Identifier: Apache-2.0
# Added by SpaceAI (2026) to the fork of Genesis: the sensors of the contacts of the FEM vertices and the MPM particles
# with the rigid geoms, per point and per rigid link.
from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple

import torch

import genesis as gs
from genesis.engine.couplers.legacy_coupler import LegacyCoupler, LegacyCouplerState
from genesis.engine.entities import MPMEntity
from genesis.options.sensors import DeformableContact as DeformableContactOptions
from genesis.options.sensors import DeformableContactForce as DeformableContactForceOptions
from genesis.utils.data import opt_in
from genesis.utils.geom import inv_transform_by_quat
from genesis.utils.misc import concat_with_tensor, make_tensor_field

from .base_sensor import RigidSensorMetadataMixin, RigidSensorMixin, SimpleSensor, SimpleSensorMetadata

if TYPE_CHECKING:
    from genesis.engine.couplers.sap_coupler import SAPCoupler
    from genesis.engine.solvers import FEMSolver, MPMSolver

    from .sensor_manager import SensorManager


@dataclass
class DeformableContactSensorMetadata(SimpleSensorMetadata):
    """
    Shared state for all DeformableContactSensor instances in a scene.

    The sensors gather the quantities of the FEM vertices and of the MPM particles into their cache, laid out per point
    as the three components of the force, the normal force, the pressure and the slip ratio.
    """

    coupler: "LegacyCoupler | SAPCoupler | None" = None
    fem_solver: "FEMSolver | None" = None
    mpm_solver: "MPMSolver | None" = None
    # For the elements of the cache that the FEM sensors hold, their columns in the cache and the index of the quantity
    # each holds among those of every FEM vertex
    fem_cache_col: torch.Tensor = make_tensor_field((0,), dtype_factory=lambda: gs.tc_int)
    fem_cache_idx: torch.Tensor = make_tensor_field((0,), dtype_factory=lambda: gs.tc_int)
    # The global vertices of the surface triangles of the sensed FEM entities, which give the area around each vertex
    tris_verts_idx: torch.Tensor = make_tensor_field((0, 3), dtype_factory=lambda: gs.tc_int)
    # Likewise for the MPM sensors, the index running over the quantities of the sensed particles in the order of
    # `particles_idx`, the global particles of the sensed MPM entities
    mpm_cache_col: torch.Tensor = make_tensor_field((0,), dtype_factory=lambda: gs.tc_int)
    mpm_cache_idx: torch.Tensor = make_tensor_field((0,), dtype_factory=lambda: gs.tc_int)
    particles_idx: torch.Tensor = make_tensor_field((0,), dtype_factory=lambda: gs.tc_int)


class DeformableContactReturnType(NamedTuple):
    force: torch.Tensor
    """The force the rigid geoms exert on each vertex or particle, in N in the world frame."""
    normal_force: torch.Tensor
    """The part of the force along the normals of the geoms, in N."""
    pressure: torch.Tensor
    """The normal stress of the contact at each vertex or particle, in Pa."""
    slip_ratio: torch.Tensor
    """The tangential force over the largest one the friction of the geoms bears, from 0 to 1."""


class DeformableContactSensor(
    SimpleSensor[DeformableContactOptions, None, DeformableContactSensorMetadata, DeformableContactReturnType]
):
    """
    Sensor of the contact of each vertex of a FEM entity, or each particle of a MPM entity, with the rigid geoms (see
    'gs.sensors.DeformableContact').

    The contact area around a FEM vertex is a third of the area of its incident surface triangles whose vertices are all
    in contact, at the end of the step. The pressure at a MPM particle in contact is the normal stress of the particle
    along the normal of the contact.
    """

    def __init__(
        self,
        options: DeformableContactOptions,
        idx: int,
        shared_context: None,
        shared_metadata: DeformableContactSensorMetadata,
        manager: "SensorManager",
    ):
        entity = manager.sim.entities[options.entity_idx]
        # The number of points sets the return format, which the base constructor reads
        self._n_points = entity.n_particles if isinstance(entity, MPMEntity) else entity.n_vertices
        super().__init__(options, idx, shared_context, shared_metadata, manager)
        # The coupler records the contacts of the MPM particles for the scenes that sense them alone
        if isinstance(entity, MPMEntity):
            opt_in(LegacyCouplerState.mpm_contact)

    def _get_return_format(self) -> tuple[tuple[int, ...], ...]:
        return ((self._n_points, 3), (self._n_points,), (self._n_points,), (self._n_points,))

    @classmethod
    def _get_cache_dtype(cls) -> torch.dtype:
        return gs.tc_float

    @gs.assert_unbuilt
    def build(self):
        super().build()

        metadata = self._shared_metadata
        if metadata.coupler is None:
            metadata.coupler = self._manager.sim.coupler
            metadata.fem_solver = self._manager.sim.fem_solver
            metadata.mpm_solver = self._manager.sim.mpm_solver

        entity = self._manager.sim.entities[self._options.entity_idx]
        cache_start = sum(metadata.cache_sizes[:-1])
        cache_col = torch.arange(cache_start, cache_start + 6 * self._n_points, dtype=gs.tc_int, device=gs.device)
        points_idx = torch.arange(self._n_points, dtype=gs.tc_int, device=gs.device)
        if isinstance(entity, MPMEntity):
            particles_idx = points_idx + entity.particle_start
            points_idx = points_idx + len(metadata.particles_idx)
            metadata.particles_idx = concat_with_tensor(metadata.particles_idx, particles_idx, dim=0)
        else:
            points_idx = points_idx + entity.v_start
            tris_verts_idx = (
                torch.as_tensor(entity.surface_triangles, dtype=gs.tc_int, device=gs.device) + entity.v_start
            )
            metadata.tris_verts_idx = concat_with_tensor(metadata.tris_verts_idx, tris_verts_idx, dim=0)
        # Each point has 6 quantities (see DeformableContactSensorMetadata)
        quantities_idx = 6 * points_idx
        force_idx = quantities_idx[:, None] + torch.arange(3, dtype=gs.tc_int, device=gs.device)
        cache_idx = torch.cat([force_idx.flatten(), quantities_idx + 3, quantities_idx + 4, quantities_idx + 5])
        if isinstance(entity, MPMEntity):
            metadata.mpm_cache_col = concat_with_tensor(metadata.mpm_cache_col, cache_col, dim=0)
            metadata.mpm_cache_idx = concat_with_tensor(metadata.mpm_cache_idx, cache_idx, dim=0)
        else:
            metadata.fem_cache_col = concat_with_tensor(metadata.fem_cache_col, cache_col, dim=0)
            metadata.fem_cache_idx = concat_with_tensor(metadata.fem_cache_idx, cache_idx, dim=0)

    @classmethod
    def _update_raw_data(
        cls,
        shared_context: None,
        shared_metadata: DeformableContactSensorMetadata,
        raw_data_T: torch.Tensor,
    ):
        # The cache of the sensors holds the environments last, one of them for a scene without parallel environments
        if len(shared_metadata.fem_cache_col) > 0:
            force, normal_force, _, slip_ratio = shared_metadata.coupler.get_fem_verts_contact()
            verts_pos = shared_metadata.fem_solver.get_verts_pos()
            tris_pos = verts_pos[..., shared_metadata.tris_verts_idx, :]
            tris_edges = tris_pos[..., 1:, :] - tris_pos[..., :1, :]
            tris_cross = torch.cross(tris_edges[..., 0, :], tris_edges[..., 1, :], dim=-1)
            tris_area = 0.5 * torch.linalg.norm(tris_cross, dim=-1)
            # A triangle with a vertex out of contact, such as a side face along the contact, carries no pressure
            tris_is_in_contact = (normal_force[..., shared_metadata.tris_verts_idx] > gs.EPS).all(dim=-1)
            tris_area = torch.where(tris_is_in_contact, tris_area, 0.0)
            verts_area = torch.zeros_like(normal_force)
            for i_c in range(3):
                verts_area.index_add_(-1, shared_metadata.tris_verts_idx[:, i_c], tris_area / 3.0)
            pressure = torch.where(verts_area > gs.EPS, normal_force / verts_area.clamp(min=gs.EPS), 0.0)
            verts_quantities = torch.cat([force, torch.stack([normal_force, pressure, slip_ratio], dim=-1)], dim=-1)
            verts_quantities = verts_quantities.reshape(-1, verts_quantities.shape[-2] * 6)
            raw_data_T[shared_metadata.fem_cache_col] = verts_quantities[:, shared_metadata.fem_cache_idx].T
        if len(shared_metadata.mpm_cache_col) > 0:
            # The options of the sensor accept a MPM entity under the legacy coupler alone
            assert isinstance(shared_metadata.coupler, LegacyCoupler)
            force, normal_force, normal, slip_ratio = shared_metadata.coupler.get_mpm_particles_contact()
            particles_idx = shared_metadata.particles_idx
            force, normal_force = force[..., particles_idx, :], normal_force[..., particles_idx]
            normal, slip_ratio = normal[..., particles_idx, :], slip_ratio[..., particles_idx]
            stress = shared_metadata.mpm_solver.get_particles_stress(particles_idx)
            # The geoms push the particles along their normals, which a compressive normal stress balances
            normal_stress = -torch.einsum("...i,...ij,...j->...", normal, stress, normal)
            pressure = torch.where(normal_force > gs.EPS, normal_stress.clamp(min=0.0), 0.0)
            particles_quantities = torch.cat([force, torch.stack([normal_force, pressure, slip_ratio], dim=-1)], dim=-1)
            particles_quantities = particles_quantities.reshape(-1, particles_quantities.shape[-2] * 6)
            raw_data_T[shared_metadata.mpm_cache_col] = particles_quantities[:, shared_metadata.mpm_cache_idx].T


@dataclass
class DeformableContactForceSensorMetadata(RigidSensorMetadataMixin, SimpleSensorMetadata):
    """
    Shared state for all DeformableContactForceSensor instances in a scene.
    """

    coupler: "LegacyCoupler | None" = None


class DeformableContactForceSensor(
    RigidSensorMixin[DeformableContactForceSensorMetadata],
    SimpleSensor[DeformableContactForceOptions, None, DeformableContactForceSensorMetadata],
):
    """
    Sensor of the force the FEM and MPM entities exert on a rigid link through their contacts, in its local frame (see
    'gs.sensors.DeformableContactForce').
    """

    def __init__(
        self,
        options: DeformableContactForceOptions,
        idx: int,
        shared_context: None,
        shared_metadata: DeformableContactForceSensorMetadata,
        manager: "SensorManager",
    ):
        super().__init__(options, idx, shared_context, shared_metadata, manager)
        # The coupler records the contacts of the rigid links for the scenes that sense them alone
        opt_in(LegacyCouplerState.links_contact)

    @gs.assert_unbuilt
    def build(self):
        super().build()
        if self._shared_metadata.coupler is None:
            self._shared_metadata.coupler = self._manager.sim.coupler

    def _get_return_format(self) -> tuple[int, ...]:
        return (3,)

    @classmethod
    def _get_cache_dtype(cls) -> torch.dtype:
        return gs.tc_float

    @classmethod
    def _update_raw_data(
        cls,
        shared_context: None,
        shared_metadata: DeformableContactForceSensorMetadata,
        raw_data_T: torch.Tensor,
    ):
        # The options of the sensor require the legacy coupler
        assert isinstance(shared_metadata.coupler, LegacyCoupler)
        assert shared_metadata.solver is not None
        links_force = shared_metadata.coupler.get_links_deformable_force()
        links_quat = shared_metadata.solver.get_links_quat()
        if shared_metadata.solver.n_envs == 0:
            links_force, links_quat = links_force[None], links_quat[None]
        links_idx = shared_metadata.links_idx
        sensors_force = inv_transform_by_quat(links_force[:, links_idx], links_quat[:, links_idx])
        raw_data_T[:] = sensors_force.permute(1, 2, 0).reshape(-1, sensors_force.shape[0])
