"""Differential-privacy mechanism interface (plan §6.5).

Shared analytics never leave the system un-noised. A :class:`DPMechanism`
adds calibrated Laplace (counts/histograms) or Gaussian (real aggregates)
noise sized to the query's sensitivity and the ε it is permitted to spend.
The budget is tracked separately by :class:`PrivacyAccountant`.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class DPMechanism(Protocol):
    name: str

    def laplace(self, value: float, sensitivity: float, epsilon: float) -> float:
        """Return ``value`` with Laplace noise calibrated to Δ/ε."""
        ...

    def gaussian(
        self, value: float, sensitivity: float, epsilon: float, delta: float
    ) -> float:
        """Return ``value`` with Gaussian noise calibrated to (ε, δ)."""
        ...


__all__ = ["DPMechanism"]
