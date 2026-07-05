"""P1 engine unit tests — pure, no DB (plan §12, §14).

Each test proves the property that makes its engine correct: PSI intersection,
LSH recall on near-duplicates, union-find consolidation, HE add/scalar-mul vs
a plaintext oracle, DP noise + budget accounting, and PPR/diffusion on toy
graphs.
"""

from __future__ import annotations

import networkx as nx
import pytest

from app.engines.dp.accountant import PrivacyAccountant
from app.engines.dp.opendp_mech import build_dp_mechanism
from app.engines.graph.base import STRENGTH_ATTR
from app.engines.graph.builder import EdgeSpec, NodeSpec, build_graph, neighborhood
from app.engines.graph.diffusion import DiffusionPropagation
from app.engines.graph.pagerank import PageRankPropagation
from app.engines.he.null import NullHEBackend
from app.engines.he.paillier_phe import PaillierHEBackend
from app.engines.psi.base import PsiItem
from app.engines.psi.ecdh import EcdhPsiEngine
from app.engines.psi.hmac_simple import HmacPsiEngine
from app.engines.resolution.minhash_lsh import LshRecord, MinHashLsh
from app.engines.resolution.union_find import UnionFind
from utils.hashing import hmac_token


@pytest.mark.parametrize("engine", [HmacPsiEngine(), EcdhPsiEngine()])
def test_psi_matches_shared_identifier(engine: object) -> None:
    parties = {
        "A": [PsiItem("A:1", hmac_token("pan", "ABCDE1234F"))],
        "B": [PsiItem("B:9", hmac_token("pan", "abcde1234f"))],  # normalizes equal
        "C": [PsiItem("C:5", hmac_token("pan", "XXXXX0000X"))],  # no match
    }
    groups = engine.intersect(parties)  # type: ignore[attr-defined]
    assert any(set(g) == {"A:1", "B:9"} for g in groups)
    assert all("C:5" not in g for g in groups)


def test_lsh_recovers_near_duplicates() -> None:
    lsh = MinHashLsh(num_perm=128, bands=64, threshold=0.3)
    records = [
        LshRecord("a", "john smith 12 baker street"),
        LshRecord("b", "jon smith 12 baker street"),  # near-dup of a
        LshRecord("c", "alice brown 9 queen road"),
    ]
    pairs = lsh.candidate_pairs(records)
    flat = {frozenset(p) for p in pairs}
    assert frozenset({"a", "b"}) in flat
    assert frozenset({"a", "c"}) not in flat


def test_union_find_consolidates_components() -> None:
    uf = UnionFind()
    uf.union_group(["A:1", "B:9"])  # PSI link
    uf.union_pairs([("B:9", "C:3")])  # fuzzy link -> transitive with A:1
    uf.add("D:7")  # singleton
    comps = {frozenset(c) for c in uf.components()}
    assert frozenset({"A:1", "B:9", "C:3"}) in comps
    assert frozenset({"D:7"}) in comps


@pytest.mark.parametrize(
    "backend",
    [NullHEBackend()],
)
def test_he_add_and_scalar_mul_match_plaintext(backend: object) -> None:
    enc = backend.encrypt  # type: ignore[attr-defined]
    a, b = enc(3.5), enc(1.25)
    total = backend.decrypt(backend.add(a, b))  # type: ignore[attr-defined]
    assert total == pytest.approx(4.75)
    scaled = backend.decrypt(backend.mul_plain(enc(2.0), 4.0))  # type: ignore[attr-defined]
    assert scaled == pytest.approx(8.0)
    summed = backend.decrypt(backend.sum([enc(1.0), enc(2.0), enc(3.0)]))  # type: ignore[attr-defined]
    assert summed == pytest.approx(6.0)


def test_paillier_homomorphism_vs_plaintext() -> None:
    from phe import paillier

    pub, priv = paillier.generate_paillier_keypair(n_length=512)
    backend = PaillierHEBackend(pub, priv)
    a, b = backend.encrypt(10.0), backend.encrypt(2.5)
    assert backend.decrypt(backend.add(a, b)) == pytest.approx(12.5, abs=1e-6)
    assert backend.decrypt(backend.mul_plain(a, 3.0)) == pytest.approx(30.0, abs=1e-6)


def test_dp_noise_is_bounded_and_centered() -> None:
    mech = build_dp_mechanism("opendp")
    samples = [mech.laplace(100.0, sensitivity=1.0, epsilon=1.0) for _ in range(400)]
    mean = sum(samples) / len(samples)
    # Noise is centered on the true value; mean should be close to 100.
    assert abs(mean - 100.0) < 5.0


def test_zcdp_accountant_refuses_over_budget() -> None:
    acct = PrivacyAccountant()
    first = acct.evaluate(
        rho_spent=0.0, epsilon_query=0.5, epsilon_cap=5.0, delta=1e-6
    )
    assert first.allowed and first.rho_cost > 0
    # A large query that blows the remaining budget must be refused.
    blocked = acct.evaluate(
        rho_spent=first.rho_cost, epsilon_query=5.0, epsilon_cap=5.0, delta=1e-6
    )
    assert not blocked.allowed


def _toy_graph() -> nx.MultiDiGraph:
    nodes = [NodeSpec(n) for n in ("seed", "x", "y", "z")]
    edges = [
        EdgeSpec("e1", "seed", "x", "shares", 0.9),
        EdgeSpec("e2", "x", "y", "shares", 0.8),
        EdgeSpec("e3", "y", "z", "shares", 0.1),
    ]
    return build_graph(nodes, edges)


def test_pagerank_ranks_neighbors_of_seed_highest() -> None:
    graph = _toy_graph()
    scores = PageRankPropagation().propagate(graph, {"seed": 1.0}, damping=0.85)
    assert scores["seed"] > 0
    assert scores["x"] > scores["z"]


def test_diffusion_decays_with_distance() -> None:
    graph = _toy_graph()
    scores = DiffusionPropagation().propagate(
        graph, {"seed": 1.0}, decay=0.6, max_hops=4
    )
    assert scores["seed"] == pytest.approx(1.0)
    assert scores["x"] > scores["y"] > scores["z"]


def test_neighborhood_is_bounded() -> None:
    graph = _toy_graph()
    sub = neighborhood(graph, "seed", hops=1)
    assert set(sub.nodes()) == {"seed", "x"}
    assert sub.edges[("seed", "x", "e1")][STRENGTH_ATTR] == pytest.approx(0.9)
