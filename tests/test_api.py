"""Integration, invariant, and lifecycle tests (plan §14).

Run over the app on an in-memory SQLite DB via httpx AsyncClient. They assert
anonymous-only outputs and the hard invariants I1–I4.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.db.database import session_factory
from app.models.consortium import BlindedToken, IdentityBankLink
from utils.hashing import hmac_token

DEMO_PARAMS = {"banks": 3, "customers": 200, "seed": 7}


async def _run_demo(client: AsyncClient) -> dict:
    res = await client.post("/api/v1/demo/run", json=DEMO_PARAMS)
    assert res.status_code == 200, res.text
    return res.json()["data"]


@pytest.mark.asyncio
async def test_demo_run_full_pipeline(client: AsyncClient) -> None:
    data = await _run_demo(client)
    assert data["entities"] > 0
    assert data["edges"] > 0
    assert "recall" in data["validation"]
    # Output is anonymous: top node ids are UUID-ish, never emails/PAN.
    for node in data["flagged_top"]:
        assert "@" not in node["node_id"]


@pytest.mark.asyncio
async def test_incremental_contribution_and_resolution(client: AsyncClient) -> None:
    bank = (
        await client.post(
            "/api/v1/banks/register", json={"name": "Alpha", "code": "ALPHA"}
        )
    ).json()["data"]
    payload = {
        "source": "api",
        "records": [
            {
                "ref_token": hmac_token("ref", "c1"),
                "field_tokens": {"pan": hmac_token("pan", "ABCDE1234F")},
                "relationships": [],
            },
            {
                "ref_token": hmac_token("ref", "c2"),
                "field_tokens": {"phone": hmac_token("phone", "9991112222")},
                "relationships": [],
            },
        ],
    }
    contrib = await client.post(
        f"/api/v1/banks/{bank['id']}/contributions", json=payload
    )
    assert contrib.status_code == 201, contrib.text
    assert contrib.json()["data"]["record_count"] == 2

    resolve = await client.post("/api/v1/entities/resolve", json={})
    assert resolve.status_code == 200
    listed = (await client.get("/api/v1/entities/list")).json()["data"]
    assert listed["total"] == 2


@pytest.mark.asyncio
async def test_raw_pii_is_rejected_by_schema(client: AsyncClient) -> None:
    """Invariant I1 at the boundary: raw PII payloads are refused (422)."""

    bank = (
        await client.post(
            "/api/v1/banks/register", json={"name": "Beta", "code": "BETA"}
        )
    ).json()["data"]
    bad = {
        "source": "api",
        "records": [
            {
                "ref_token": hmac_token("ref", "x"),
                "field_tokens": {"email": "victim@example.com"},  # raw PII!
                "relationships": [],
            }
        ],
    }
    res = await client.post(f"/api/v1/banks/{bank['id']}/contributions", json=bad)
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_invariant_i1_no_raw_pii_in_store(client: AsyncClient) -> None:
    """No stored token column holds a raw email / PAN / long digit run."""

    await _run_demo(client)
    async with session_factory() as session:
        tokens = (await session.execute(select(BlindedToken))).scalars().all()
        links = (await session.execute(select(IdentityBankLink))).scalars().all()
    assert tokens, "expected blinded tokens after seeding"
    for tok in tokens:
        assert len(tok.token) == 64 and "@" not in tok.token
    for link in links:
        assert "@" not in link.local_ref_token


@pytest.mark.asyncio
async def test_invariant_i3_budget_exhaustion_returns_429(client: AsyncClient) -> None:
    await _run_demo(client)
    saw_429 = False
    for _ in range(25):
        res = await client.get("/api/v1/analytics/summary?consumer=greedy")
        if res.status_code == 429:
            saw_429 = True
            break
        assert res.status_code == 200
    assert saw_429, "budget should eventually be exhausted"


@pytest.mark.asyncio
async def test_invariant_i4_keys_never_serialized(client: AsyncClient) -> None:
    data = await _run_demo(client)
    node_id = data["flagged_top"][0]["node_id"]
    res = await client.post(
        "/api/v1/queries/risk", json={"anonymous_id": node_id, "consumer": "auditor"}
    )
    body = res.json()
    assert res.status_code == 200
    # The authorized response carries the decrypted value but no key material.
    text = res.text.lower()
    for forbidden in ("private", "secret", "paillier", "-----begin"):
        assert forbidden not in text
    assert body["data"]["decrypted"] is True


@pytest.mark.asyncio
async def test_lifecycle_prune_then_reseed(client: AsyncClient) -> None:
    first = await _run_demo(client)
    prune = await client.post("/api/v1/admin/prune", json={"reset_keys": False})
    assert prune.status_code == 200
    after = (await client.get("/api/v1/graph/stats")).json()["data"]
    assert after["nodes"] == 0

    reseed = await client.post("/api/v1/datasets/seed")
    assert reseed.status_code == 200
    # Same datasets → same entity count as the first run.
    assert reseed.json()["data"]["entities_total"] == first["entities"]


@pytest.mark.asyncio
async def test_graph_rehydrates_from_persistent_tables(client: AsyncClient) -> None:
    """Graph is derived state: clearing + rebuilding restores it from SQLite."""

    data = await _run_demo(client)
    rebuilt = (await client.post("/api/v1/graph/rebuild")).json()["data"]
    assert rebuilt["nodes"] == data["entities"]
