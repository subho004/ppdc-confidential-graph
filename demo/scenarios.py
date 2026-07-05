"""Named fraud-scenario tags and helpers (plan §10.1).

Scenario tags label planted fraud so validation can measure detection without
ever feeding labels into the live path (invariant I2).
"""

from __future__ import annotations

SCENARIOS = (
    "FraudRing",
    "MoneyMule",
    "SyntheticIdentity",
    "LoanDefaulter",
    "StolenIdentity",
    "Watchlist",
)

# Per-scenario edge type used when wiring the planted structure.
SCENARIO_EDGE_TYPE = {
    "FraudRing": "shares",
    "MoneyMule": "transacted_with",
    "SyntheticIdentity": "uses",
    "LoanDefaulter": "shares",
    "StolenIdentity": "uses",
    "Watchlist": "shares",
}


__all__ = ["SCENARIOS", "SCENARIO_EDGE_TYPE"]
