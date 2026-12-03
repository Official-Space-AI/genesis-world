# SPDX-FileCopyrightText: Copyright (c) 2026 SpaceAI
# SPDX-License-Identifier: Apache-2.0
# Added by SpaceAI (2026) to the fork of Genesis: the sensor of the contacts of the FEM vertices with the rigid geoms.
from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple

import torch

import genesis as gs
from genesis.options.sensors import DeformableContact as DeformableContactOptions
from genesis.utils.misc import concat_with_tensor, make_tensor_field

from .base_sensor import SimpleSensor, SimpleSensorMetadata

if TYPE_CHECKING:
    from genesis.engine.couplers import LegacyCoupler
    from genesis.engine.couplers.sap_coupler import SAPCoupler
    from genesis.engine.solvers import FEMSolver

    from .sensor_manager import SensorManager


@dataclass
class DeformableContactSensorMetadata(SimpleSensorMetadata):
    """
    Shared state for all DeformableContactSensor instances in a scene.

    The sensors gather the quantities of the vertices of the FEM solver into their cache, laid out per vertex as the
    three components of the force, the normal force, the pressure and the slip ratio.
    """

    coupler: "LegacyCoupler | SAPCoupler | None" = None
    fem_solver: "FEMSolver | None" = None
    # For each element of the cache, the index of the quantity it holds among those of every vertex
    cache_idx: torch.Tensor = make_tensor_field((0,), dtype_factory=lambda: gs.tc_int)
    # The global vertices of the surface triangles of the sensed entities, which the area around a vertex follows from
    tris_verts_idx: torch.Tensor = make_tensor_field((0, 3), dtype_factory=lambda: gs.tc_int)


class DeformableContactReturnType(NamedTuple):
    force: torch.Tensor
    """The force the rigid geoms exert on each vertex, in N in the world frame."""
    normal_force: torch.Tensor
    """The part of the force along the normals of the geoms, in N."""
    pressure: torch.Tensor
    """The normal force over the area of the surface around the vertex, in Pa."""
    slip_ratio: torch.Tensor
    """The tangential force over the largest one the friction of the geoms bears, from 0 to 1."""


class DeformableContactSensor(
    SimpleSensor[DeformableContactOptions, None, DeformableContactSensorMetadata, DeformableContactReturnType]
):
    """
    Sensor of the contact of each vertex of a FEM entity with the rigid geoms (see 'gs.sensors.DeformableContact').

    The contact area around a vertex is a third of the area of its incident surface triangles whose vertices are all in
    contact, at the end of the step.
    """

    def __init__(
        self,
        options: DeformableContactOptions,
        idx: int,
        shared_context: None,
        shared_metadata: DeformableContactSensorMetadata,
        manager: "SensorManager",
    ):
        # The number of vertices sets the return format, which the base constructor reads
        self._n_vertices = manager.sim.entities[options.entity_idx].n_vertices
        super().__init__(options, idx, shared_context, shared_metadata, manager)

    def _get_return_format(self) -> tuple[tuple[int, ...], ...]:
        return ((self._n_vertices, 3), (self._n_vertices,), (self._n_vertices,), (self._n_vertices,))

    @classmethod
    def _get_cache_dtype(cls) -> torch.dtype:
        return gs.tc_float

    @gs.assert_unbuilt
    def build(self):
        super().build()

        if self._shared_metadata.fem_solver is None:
            self._shared_metadata.coupler = self._manager.sim.coupler
            self._shared_metadata.fem_solver = self._manager.sim.fem_solver

        entity = self._manager.sim.entities[self._options.entity_idx]
        verts_idx = torch.arange(entity.n_vertices, dtype=gs.tc_int, device=gs.device) + entity.v_start
        # Each vertex has 6 quantities (see DeformableContactSensorMetadata)
        quantities_idx = 6 * verts_idx
        force_idx = quantities_idx[:, None] + torch.arange(3, dtype=gs.tc_int, device=gs.device)
        cache_idx = torch.cat([force_idx.flatten(), quantities_idx + 3, quantities_idx + 4, quantities_idx + 5])
        self._shared_metadata.cache_idx = concat_with_tensor(self._shared_metadata.cache_idx, cache_idx, dim=0)
        tris_verts_idx = torch.as_tensor(entity.surface_triangles, dtype=gs.tc_int, device=gs.device) + entity.v_start
        self._shared_metadata.tris_verts_idx = concat_with_tensor(
            self._shared_metadata.tris_verts_idx, tris_verts_idx, dim=0
        )

    @classmethod
    def _update_raw_data(
        cls,
        shared_context: None,
        shared_metadata: DeformableContactSensorMetadata,
        raw_data_T: torch.Tensor,
    ):
        force, normal_force, slip_ratio = shared_metadata.coupler.get_fem_verts_contact()
        verts_pos = shared_metadata.fem_solver.get_verts_pos()

        tris_pos = verts_pos[..., shared_metadata.tris_verts_idx, :]
        tris_edges = tris_pos[..., 1:, :] - tris_pos[..., :1, :]
        tris_area = 0.5 * torch.linalg.norm(torch.cross(tris_edges[..., 0, :], tris_edges[..., 1, :], dim=-1), dim=-1)
        # A triangle with a vertex out of contact, such as a side face along the contact, carries no pressure
        tris_is_in_contact = (normal_force[..., shared_metadata.tris_verts_idx] > gs.EPS).all(dim=-1)
        tris_area = torch.where(tris_is_in_contact, tris_area, 0.0)
        verts_area = torch.zeros_like(normal_force)
        for i_c in range(3):
            verts_area.index_add_(-1, shared_metadata.tris_verts_idx[:, i_c], tris_area / 3.0)
        pressure = torch.where(verts_area > gs.EPS, normal_force / verts_area.clamp(min=gs.EPS), 0.0)

        verts_quantities = torch.cat([force, torch.stack([normal_force, pressure, slip_ratio], dim=-1)], dim=-1)
        sensors_data = verts_quantities.reshape(*verts_quantities.shape[:-2], -1)[..., shared_metadata.cache_idx]
        # The cache of the sensors holds the environments last, one of them for a scene without parallel environments
        raw_data_T.copy_(sensors_data.reshape(-1, sensors_data.shape[-1]).T)
