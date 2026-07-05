"""OpenDP-backed DP mechanism, with a no-noise null fallback.

OpenDP (Harvard) provides vetted Laplace/Gaussian samplers. We size the noise
ourselves from the query's sensitivity and ε (the libraries don't track the
budget — that's the accountant's job). If OpenDP is unavailable the null
mechanism keeps the app bootable (§13.5) — it adds **no** noise and is only
acceptable for tests/local demos.
"""

from __future__ import annotations

import math

from app.core.logging import get_logger

logger = get_logger(__name__)

try:
    import opendp.prelude as dp

    dp.enable_features("contrib")
    OPENDP_AVAILABLE = True
except Exception:  # pragma: no cover - environment dependent
    dp = None  # type: ignore[assignment]
    OPENDP_AVAILABLE = False


def _gaussian_sigma(sensitivity: float, epsilon: float, delta: float) -> float:
    """Classic Gaussian-mechanism standard deviation for (ε, δ)-DP."""

    epsilon = max(epsilon, 1e-9)
    return math.sqrt(2.0 * math.log(1.25 / delta)) * sensitivity / epsilon


class OpenDpMechanism:
    """Laplace/Gaussian noise via OpenDP samplers."""

    name = "opendp"

    def __init__(self) -> None:
        if not OPENDP_AVAILABLE:
            raise RuntimeError("OpenDP is not installed")
        self._space = (
            dp.atom_domain(T=float, nan=False),
            dp.absolute_distance(T=float),
        )

    def laplace(self, value: float, sensitivity: float, epsilon: float) -> float:
        scale = sensitivity / max(epsilon, 1e-9)
        meas = dp.m.make_laplace(*self._space, scale=scale)
        return float(meas(float(value)))

    def gaussian(
        self, value: float, sensitivity: float, epsilon: float, delta: float
    ) -> float:
        scale = _gaussian_sigma(sensitivity, epsilon, delta)
        meas = dp.m.make_gaussian(*self._space, scale=scale)
        return float(meas(float(value)))


class NullDpMechanism:
    """No-noise fallback (NOT private) — keeps the app running without OpenDP."""

    name = "null"

    def laplace(self, value: float, sensitivity: float, epsilon: float) -> float:
        return float(value)

    def gaussian(
        self, value: float, sensitivity: float, epsilon: float, delta: float
    ) -> float:
        return float(value)


def build_dp_mechanism(choice: str) -> "OpenDpMechanism | NullDpMechanism":
    """Construct the configured mechanism, degrading gracefully."""

    choice = choice.lower()
    if choice == "null":
        return NullDpMechanism()
    if choice in {"opendp", "auto"} and OPENDP_AVAILABLE:
        return OpenDpMechanism()
    logger.warning("OpenDP unavailable; using no-noise null DP mechanism")
    return NullDpMechanism()


__all__ = [
    "OpenDpMechanism",
    "NullDpMechanism",
    "build_dp_mechanism",
    "OPENDP_AVAILABLE",
]
