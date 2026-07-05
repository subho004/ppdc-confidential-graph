"""Synthetic dataset generator (plan §10.1).

Writes file-based seed datasets to ``demo/datasets/``: realistic PII per bank
(the only place raw PII exists — consumed locally at seed time and never stored,
invariant I1), planted cross-bank shared identities (resolvable by PSI), planted
intra-bank relationship edges, injected fraud scenarios, and a ground-truth file
used only for validation (invariant I2). A fixed RNG seed makes output
reproducible.
"""

from __future__ import annotations

import string
from pathlib import Path

import numpy as np
from faker import Faker

from app.core.logging import get_logger
from demo.scenarios import SCENARIO_EDGE_TYPE, SCENARIOS
from utils.csvio import write_csv, write_json

logger = get_logger(__name__)

_BANK_FILE = "banks.csv"
_CUSTOMER_FILE = "customers.csv"
_REL_FILE = "relationships.csv"
_TRUTH_FILE = "ground_truth.json"


def _pan(rng: np.random.Generator) -> str:
    letters = "".join(rng.choice(list(string.ascii_uppercase), size=5))
    digits = "".join(str(d) for d in rng.integers(0, 10, size=4))
    return f"{letters}{digits}{rng.choice(list(string.ascii_uppercase))}"


def _aadhaar(rng: np.random.Generator) -> str:
    return "".join(str(d) for d in rng.integers(0, 10, size=12))


def _phone(rng: np.random.Generator) -> str:
    return "9" + "".join(str(d) for d in rng.integers(0, 10, size=9))


def generate_datasets(
    *, banks: int, customers: int, seed: int, out_dir: Path
) -> dict[str, int]:
    """Generate and write all dataset files; return per-file row counts."""

    rng = np.random.default_rng(seed)
    fake = Faker()
    Faker.seed(seed)
    fake.seed_instance(seed)
    out_dir = Path(out_dir)

    bank_codes = [f"BANK{i + 1}" for i in range(banks)]
    bank_rows = [
        {"bank_code": code, "name": f"{fake.company()} Bank"} for code in bank_codes
    ]

    # Pool of shared identities reused across banks → cross-bank PSI links.
    shared_pool_size = max(1, customers // 20)
    shared_pool = [
        {
            "pan": _pan(rng),
            "aadhaar": _aadhaar(rng),
            "phone": _phone(rng),
            "email": fake.email(),
            "address": fake.address().replace("\n", ", "),
        }
        for _ in range(shared_pool_size)
    ]

    customer_rows: list[dict[str, object]] = []
    rel_rows: list[dict[str, object]] = []
    fraud_entities: list[dict[str, object]] = []

    per_bank = max(1, customers // banks)
    for code in bank_codes:
        refs = _generate_bank_customers(
            code, per_bank, rng, fake, shared_pool, customer_rows
        )
        _plant_relationships_and_fraud(code, refs, rng, rel_rows, fraud_entities)

    write_csv(out_dir / _BANK_FILE, bank_rows, ["bank_code", "name"])
    write_csv(
        out_dir / _CUSTOMER_FILE,
        customer_rows,  # type: ignore[arg-type]
        ["bank_code", "local_ref", "pan", "aadhaar", "phone", "email", "address", "lat", "lon"],
    )
    write_csv(
        out_dir / _REL_FILE,
        rel_rows,  # type: ignore[arg-type]
        ["bank_code", "src_local_ref", "dst_local_ref", "edge_type", "strength"],
    )
    write_json(out_dir / _TRUTH_FILE, {"fraud_entities": fraud_entities})

    counts = {
        "banks": len(bank_rows),
        "customers": len(customer_rows),
        "relationships": len(rel_rows),
        "fraud_entities": len(fraud_entities),
    }
    logger.info("Datasets written to %s: %s", out_dir, counts)
    return counts


def _generate_bank_customers(
    code: str,
    count: int,
    rng: np.random.Generator,
    fake: Faker,
    shared_pool: list[dict[str, str]],
    customer_rows: list[dict[str, object]],
) -> list[str]:
    """Append this bank's customers; ~15% reuse a shared identity."""

    refs: list[str] = []
    for i in range(count):
        ref = f"{code}-{i}"
        refs.append(ref)
        if rng.random() < 0.15:
            ident = shared_pool[int(rng.integers(0, len(shared_pool)))]
        else:
            ident = {
                "pan": _pan(rng),
                "aadhaar": _aadhaar(rng),
                "phone": _phone(rng),
                "email": fake.email(),
                "address": fake.address().replace("\n", ", "),
            }
        customer_rows.append(
            {
                "bank_code": code,
                "local_ref": ref,
                "pan": ident["pan"],
                "aadhaar": ident["aadhaar"],
                "phone": ident["phone"],
                "email": ident["email"],
                "address": ident["address"],
                "lat": round(float(rng.uniform(8.0, 35.0)), 5),
                "lon": round(float(rng.uniform(68.0, 92.0)), 5),
            }
        )
    return refs


def _plant_relationships_and_fraud(
    code: str,
    refs: list[str],
    rng: np.random.Generator,
    rel_rows: list[dict[str, object]],
    fraud_entities: list[dict[str, object]],
) -> None:
    """Wire random benign edges plus a few dense fraud clusters per bank."""

    n = len(refs)
    # Benign sparse relationships.
    for _ in range(n // 2):
        a, b = rng.integers(0, n, size=2)
        if a == b:
            continue
        rel_rows.append(
            {
                "bank_code": code,
                "src_local_ref": refs[int(a)],
                "dst_local_ref": refs[int(b)],
                "edge_type": "shares",
                "strength": round(float(rng.uniform(0.2, 0.6)), 3),
            }
        )

    # Fraud clusters: dense, high-strength rings.
    num_clusters = max(1, n // 200)
    for c in range(num_clusters):
        scenario = SCENARIOS[c % len(SCENARIOS)]
        edge_type = SCENARIO_EDGE_TYPE[scenario]
        size = int(rng.integers(4, 8))
        members_idx = rng.choice(n, size=min(size, n), replace=False)
        members = [refs[int(i)] for i in members_idx]
        for j in range(len(members)):
            for k in range(j + 1, len(members)):
                rel_rows.append(
                    {
                        "bank_code": code,
                        "src_local_ref": members[j],
                        "dst_local_ref": members[k],
                        "edge_type": edge_type,
                        "strength": round(float(rng.uniform(0.8, 1.0)), 3),
                    }
                )
        for idx, member in enumerate(members):
            fraud_entities.append(
                {
                    "bank_code": code,
                    "local_ref": member,
                    "scenario": scenario,
                    "is_seed": idx == 0,  # one seed per ring; rest are to detect
                }
            )


__all__ = ["generate_datasets"]
