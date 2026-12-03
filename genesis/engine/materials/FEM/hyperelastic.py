# Modified by SpaceAI (2026): added to the SpaceAI fork of Genesis, with the Yeoh, Mooney-Rivlin and Ogden models.
from typing import Any, Literal

import numpy as np
from pydantic import model_validator

import quadrants as qd

import genesis as gs
import genesis.utils.geom as gu
from genesis.typing import NonNegativeFloat, PositiveFloat, ValidFloat, Vec3FType

from .elastic import Elastic


class _Hyperelastic(Elastic):
    """
    The base class of the hyperelastic FEM materials parameterized by their own coefficients.

    The energy density of each model splits into an isochoric part, a function of the deformation gradient scaled to a
    unit volume ratio J, and the volumetric part 0.5 * k * (J - 1)^2. Under small strains, each model matches linear
    elasticity of shear modulus `mu0` (see 'mu0') and bulk modulus k = 2 * mu0 * (1 + nu) / (3 * (1 - 2 * nu)). The
    Young's modulus `E` of the material is that of linear elasticity, 2 * mu0 * (1 + nu), which the material derives
    from its coefficients.

    Note
    ----
    This class should *not* be instantiated directly.
    """

    E: PositiveFloat | None = None

    @classmethod
    def _get_mu0(cls, values: dict[str, Any]) -> float:
        raise NotImplementedError

    @property
    def mu0(self) -> float:
        """The shear modulus of the model under small strains, in Pa."""
        return self._get_mu0(self.model_dump())

    # The Young's modulus derives from the coefficients before validation, which leaves a material frozen once built
    @model_validator(mode="before")
    @classmethod
    def _derive_young_modulus(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        if any(field.is_required() and name not in data for name, field in cls.model_fields.items()):
            return data
        values = {name: data.get(name, field.default) for name, field in cls.model_fields.items()}
        # An input of the wrong type is reported by the validation of its field
        try:
            mu0 = cls._get_mu0(values)
            E = 2.0 * mu0 * (1.0 + values["nu"])
        except TypeError:
            return data
        if not mu0 > 0.0:
            gs.raise_exception(f"The small-strain shear modulus of {cls.__name__} must be positive.")
        # A copy of the material carries the Young's modulus it derived, which a user cannot set to another value
        if data.get("E") is not None and not np.isclose(data["E"], E, rtol=1e-12, atol=0.0):
            gs.raise_exception(
                f"The Young's modulus of {cls.__name__} derives from its coefficients ({E}). Got {data['E']}."
            )
        return {**data, "E": E}


class Yeoh(_Hyperelastic):
    """
    The FEM material of the third-order Yeoh hyperelastic model.

    The energy density is c10 * e + c20 * e^2 + c30 * e^3 + 0.5 * k * (J - 1)^2, with e = J^(-2/3) * tr(F^T F) - 3 and
    k the bulk modulus (see 'mu0'). The small-strain shear modulus is 2 * c10.

    Parameters
    ----------
    c10 : float
        First shear coefficient (Pa).
    c20 : float
        Second shear coefficient (Pa).
    c30 : float
        Third shear coefficient (Pa).
    nu : float, optional
        Poisson ratio under small strains, which sets the bulk modulus. Default is 0.2.
    rho : float, optional
        Material density (kg/m^3). Default is 1000.
    hydroelastic_modulus : float, optional
        Hydroelastic modulus for hydroelastic contact. Default is 1e7.
    friction_mu : float, optional
        Friction coefficient. Default is 0.1.
    contact_resistance : float | None, optional
        IPC contact resistance/stiffness override. ``None`` uses the coupler global default. Default is None.

    Note
    ----
    The explicit FEM solver alone supports this model.
    """

    model: Literal["yeoh"] = "yeoh"
    c10: PositiveFloat
    c20: ValidFloat
    c30: ValidFloat

    @classmethod
    def _get_mu0(cls, values: dict[str, Any]) -> float:
        return 2.0 * values["c10"]


class MooneyRivlin(_Hyperelastic):
    """
    The FEM material of the two-parameter Mooney-Rivlin hyperelastic model.

    The energy density is c10 * (I1 - 3) + c01 * (I2 - 3) + 0.5 * k * (J - 1)^2, with I1 and I2 the first two
    invariants of the right Cauchy-Green tensor scaled to a unit volume ratio and k the bulk modulus (see 'mu0'). The
    small-strain shear modulus is 2 * (c10 + c01).

    Parameters
    ----------
    c10 : float
        First shear coefficient (Pa).
    c01 : float
        Second shear coefficient (Pa).
    nu : float, optional
        Poisson ratio under small strains, which sets the bulk modulus. Default is 0.2.
    rho : float, optional
        Material density (kg/m^3). Default is 1000.
    hydroelastic_modulus : float, optional
        Hydroelastic modulus for hydroelastic contact. Default is 1e7.
    friction_mu : float, optional
        Friction coefficient. Default is 0.1.
    contact_resistance : float | None, optional
        IPC contact resistance/stiffness override. ``None`` uses the coupler global default. Default is None.

    Note
    ----
    The explicit FEM solver alone supports this model.
    """

    model: Literal["mooney_rivlin"] = "mooney_rivlin"
    c10: PositiveFloat
    c01: NonNegativeFloat

    @classmethod
    def _get_mu0(cls, values: dict[str, Any]) -> float:
        return 2.0 * (values["c10"] + values["c01"])


class Ogden(_Hyperelastic):
    """
    The FEM material of the three-term Ogden hyperelastic model.

    The energy density is sum_p (mu_p / alpha_p) * (l1^alpha_p + l2^alpha_p + l3^alpha_p - 3) + 0.5 * k * (J - 1)^2,
    with mu_p and alpha_p the coefficients and exponents of the terms, l1, l2, l3 the principal stretches scaled to a
    unit volume ratio and k the bulk modulus (see 'mu0'). The small-strain shear modulus is 0.5 * sum_p mu_p * alpha_p.

    Parameters
    ----------
    mus : tuple of 3 floats
        Shear coefficient of each term (Pa). A term of zero coefficient is inactive.
    alphas : tuple of 3 floats
        Exponent of each term, nonzero, of the sign of its coefficient for an active term.
    nu : float, optional
        Poisson ratio under small strains, which sets the bulk modulus. Default is 0.2.
    rho : float, optional
        Material density (kg/m^3). Default is 1000.
    hydroelastic_modulus : float, optional
        Hydroelastic modulus for hydroelastic contact. Default is 1e7.
    friction_mu : float, optional
        Friction coefficient. Default is 0.1.
    contact_resistance : float | None, optional
        IPC contact resistance/stiffness override. ``None`` uses the coupler global default. Default is None.

    Note
    ----
    The explicit FEM solver alone supports this model.
    """

    model: Literal["ogden"] = "ogden"
    mus: Vec3FType
    alphas: Vec3FType

    @classmethod
    def _get_mu0(cls, values: dict[str, Any]) -> float:
        return 0.5 * sum(mu_p * alpha_p for mu_p, alpha_p in zip(values["mus"], values["alphas"]))

    def model_post_init(self, context: Any) -> None:
        if any(abs(alpha_p) < gs.EPS for alpha_p in self.alphas):
            gs.raise_exception(f"The exponents of Ogden must be nonzero. Got {self.alphas}.")
        if any(abs(mu_p) > gs.EPS and mu_p * alpha_p <= 0.0 for mu_p, alpha_p in zip(self.mus, self.alphas)):
            gs.raise_exception(
                f"Each active term of Ogden must have mu_p * alpha_p > 0. Got mus={self.mus}, alphas={self.alphas}."
            )
        super().model_post_init(context)


# The kernels take the bulk modulus k = lam + 2 / 3 * mu from the Lame parameters of the element, which the material
# derives from its small-strain shear modulus and Poisson ratio (see '_Hyperelastic'). A volume ratio J <= 0, for an
# element turned inside out, has no isochoric part: the stress and the energy turn into NaN there, which the solver
# reports through its errno once the positions take it.


@qd.func
def func_yeoh_stress(c: qd.types.vector(3), k: float, J: float, F: qd.types.matrix(3, 3)):
    """Return the first Piola-Kirchhoff stress of the Yeoh model, of coefficients `c` = (c10, c20, c30)."""
    P = qd.Matrix.zero(gs.qd_float, 3, 3) + qd.math.nan
    if J > 0.0:
        F_inv_T = F.inverse().transpose()
        scale = J ** (-2.0 / 3.0)
        I1 = scale * F.norm_sqr()
        e = I1 - 3.0
        dW_dI1 = c[0] + 2.0 * c[1] * e + 3.0 * c[2] * e**2
        P = dW_dI1 * (2.0 * scale * F - (2.0 / 3.0) * I1 * F_inv_T) + k * (J - 1.0) * J * F_inv_T
    return P


@qd.func
def func_yeoh_energy(c: qd.types.vector(3), k: float, J: float, F: qd.types.matrix(3, 3)):
    """Return the energy density of the Yeoh model, of coefficients `c` = (c10, c20, c30)."""
    energy = gs.qd_float(qd.math.nan)
    if J > 0.0:
        e = J ** (-2.0 / 3.0) * F.norm_sqr() - 3.0
        energy = c[0] * e + c[1] * e**2 + c[2] * e**3 + 0.5 * k * (J - 1.0) ** 2
    return energy


@qd.func
def func_mooney_rivlin_stress(c: qd.types.vector(2), k: float, J: float, F: qd.types.matrix(3, 3)):
    """Return the first Piola-Kirchhoff stress of the Mooney-Rivlin model, of coefficients `c` = (c10, c01)."""
    P = qd.Matrix.zero(gs.qd_float, 3, 3) + qd.math.nan
    if J > 0.0:
        F_inv_T = F.inverse().transpose()
        C = F.transpose() @ F
        I1 = C.trace()
        I2 = 0.5 * (I1**2 - (C @ C).trace())
        scale_1 = J ** (-2.0 / 3.0)
        scale_2 = J ** (-4.0 / 3.0)
        P = (
            c[0] * (2.0 * scale_1 * F - (2.0 / 3.0) * scale_1 * I1 * F_inv_T)
            + c[1] * (2.0 * scale_2 * (I1 * F - F @ C) - (4.0 / 3.0) * scale_2 * I2 * F_inv_T)
            + k * (J - 1.0) * J * F_inv_T
        )
    return P


@qd.func
def func_mooney_rivlin_energy(c: qd.types.vector(2), k: float, J: float, F: qd.types.matrix(3, 3)):
    """Return the energy density of the Mooney-Rivlin model, of coefficients `c` = (c10, c01)."""
    energy = gs.qd_float(qd.math.nan)
    if J > 0.0:
        C = F.transpose() @ F
        I1 = C.trace()
        I2 = 0.5 * (I1**2 - (C @ C).trace())
        energy = (
            c[0] * (J ** (-2.0 / 3.0) * I1 - 3.0) + c[1] * (J ** (-4.0 / 3.0) * I2 - 3.0) + 0.5 * k * (J - 1.0) ** 2
        )
    return energy


@qd.func
def func_ogden_stress(mu: qd.types.vector(3), alpha: qd.types.vector(3), k: float, J: float, F: qd.types.matrix(3, 3)):
    """
    Return the first Piola-Kirchhoff stress of the Ogden model, of coefficients `mu` and exponents `alpha`.

    With F = U S V^T, the stress is U diag(tau_i / s_i) V^T, tau_i being the principal Kirchhoff stresses.
    """
    P = qd.Matrix.zero(gs.qd_float, 3, 3) + qd.math.nan
    if J > 0.0:
        # The principal stresses are functions of the singular values alone, so equal singular values, whose singular
        # vectors are arbitrary within their eigenspace, give equal principal stresses and the same stress tensor
        U, S, V = gu.qd_svd(F)
        scale = J ** (-1.0 / 3.0)
        t = qd.Vector.zero(gs.qd_float, 3)
        for i_k in qd.static(range(3)):
            for i_p in qd.static(range(3)):
                t[i_k] = t[i_k] + mu[i_p] * (scale * S[i_k, i_k]) ** alpha[i_p]
        t_mean = t.sum() / 3.0
        D = qd.Matrix.zero(gs.qd_float, 3, 3)
        for i_k in qd.static(range(3)):
            D[i_k, i_k] = (t[i_k] - t_mean + k * J * (J - 1.0)) / S[i_k, i_k]
        P = U @ D @ V.transpose()
    return P


@qd.func
def func_ogden_energy(mu: qd.types.vector(3), alpha: qd.types.vector(3), k: float, J: float, F: qd.types.matrix(3, 3)):
    """Return the energy density of the Ogden model, of coefficients `mu` and exponents `alpha`."""
    energy = gs.qd_float(qd.math.nan)
    if J > 0.0:
        _, S, _ = gu.qd_svd(F)
        scale = J ** (-1.0 / 3.0)
        energy = 0.5 * k * (J - 1.0) ** 2
        for i_p in qd.static(range(3)):
            stretches_sum = gs.qd_float(0.0)
            for i_k in qd.static(range(3)):
                stretches_sum = stretches_sum + (scale * S[i_k, i_k]) ** alpha[i_p]
            # An inactive term holds a zero coefficient
            energy = energy + mu[i_p] / alpha[i_p] * (stretches_sum - 3.0)
    return energy


@qd.func
def func_hyperelastic_hessian_product(
    U: qd.types.matrix(3, 3),
    V: qd.types.matrix(3, 3),
    stretch: qd.types.matrix(3, 3),
    shear: qd.types.vector(6),
    dF: qd.types.matrix(3, 3),
):
    """
    Return the product of the Hessian of the energy density of a hyperelastic element with a change of deformation,
    from its eigensystem.

    In the frame G = U^T dF V of the singular vectors U and V of the deformation gradient, the block `stretch` acts on
    the diagonal of G, and each pair (i, j) of its off-diagonal entries splits into a flip mode, (G_ij + G_ji) / 2, and
    a twist mode, (G_ij - G_ji) / 2, scaled by their eigenvalues `shear[p]` and `shear[3 + p]` for the pair p in the
    order (0, 1), (0, 2), (1, 2).
    """
    PAIRS = qd.static(((0, 1), (0, 2), (1, 2)))

    G = U.transpose() @ dF @ V
    d = stretch @ qd.Vector([G[0, 0], G[1, 1], G[2, 2]], dt=gs.qd_float)
    D = qd.Matrix.zero(gs.qd_float, 3, 3)
    for i_k in qd.static(range(3)):
        D[i_k, i_k] = d[i_k]
    for i_p in qd.static(range(3)):
        i_k, j_k = qd.static(PAIRS[i_p])
        flip = 0.5 * (G[i_k, j_k] + G[j_k, i_k]) * shear[i_p]
        twist = 0.5 * (G[i_k, j_k] - G[j_k, i_k]) * shear[3 + i_p]
        D[i_k, j_k] = flip + twist
        D[j_k, i_k] = flip - twist
    return U @ D @ V.transpose()
