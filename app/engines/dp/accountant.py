"""Zero-concentrated DP (zCDP) privacy-budget accountant (plan §6.5).

This is the piece DP libraries don't give you. Each released query debits ρ
from a per-consumer budget; ρ composes by simple addition under zCDP. We
convert the accumulated ρ to an (ε, δ) figure for reporting and refuse a query
when it would push ε past the consumer's cap (invariant I3 → 429).

The accountant is **pure**: it computes on numeric state passed in by the
budget repository, which owns persistence.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BudgetDecision:
    """Outcome of a spend check."""

    allowed: bool
    rho_cost: float
    projected_epsilon: float
    remaining_epsilon: float


class PrivacyAccountant:
    """zCDP composition with conversion to (ε, δ) for budget enforcement."""

    @staticmethod
    def rho_for_epsilon(epsilon: float) -> float:
        """A pure-DP query with parameter ε satisfies (ε²/2)-zCDP."""

        return (epsilon * epsilon) / 2.0

    @staticmethod
    def epsilon_for_rho(rho: float, delta: float) -> float:
        """Convert total ρ-zCDP to an (ε, δ) guarantee (Bun & Steinke)."""

        if rho <= 0.0:
            return 0.0
        return rho + 2.0 * math.sqrt(rho * math.log(1.0 / delta))

    @staticmethod
    def rho_for_epsilon_cap(epsilon_cap: float, delta: float) -> float:
        """Invert the conversion: the ρ budget equivalent to an (ε, δ) cap.

        Solving ε = ρ + 2·√(ρ·ln(1/δ)) for ρ gives a clean budget expressed in
        ρ, so composition is plain addition and ε is reserved for reporting.
        """

        c = math.log(1.0 / delta)
        root = math.sqrt(c + epsilon_cap) - math.sqrt(c)
        return root * root

    def evaluate(
        self,
        *,
        rho_spent: float,
        epsilon_query: float,
        epsilon_cap: float,
        delta: float,
    ) -> BudgetDecision:
        """Decide whether spending ``epsilon_query`` keeps the consumer in budget."""

        rho_cost = self.rho_for_epsilon(epsilon_query)
        rho_cap = self.rho_for_epsilon_cap(epsilon_cap, delta)
        allowed = (rho_spent + rho_cost) <= rho_cap
        spent_after = rho_spent + rho_cost if allowed else rho_spent
        remaining = max(0.0, epsilon_cap - self.epsilon_for_rho(spent_after, delta))
        return BudgetDecision(
            allowed=allowed,
            rho_cost=rho_cost,
            projected_epsilon=self.epsilon_for_rho(spent_after, delta),
            remaining_epsilon=remaining,
        )


__all__ = ["PrivacyAccountant", "BudgetDecision"]
