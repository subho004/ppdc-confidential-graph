# Future Directions & Real-World Scope

> How this prototype becomes a deployed system, and the broader world it opens
> up. Companion to [`notes.md`](notes.md). Every limitation called out in the
> notes (§13) reappears here as a concrete upgrade path. The guiding principle
> from the design holds: **future work is a new adapter behind an existing
> `Protocol`, not a rewrite.**

---

## Table of contents

1. [The framing: prototype → pilot → production](#1-the-framing-prototype--pilot--production)
2. [Cryptographic hardening](#2-cryptographic-hardening)
3. [Detection upgrades: from PageRank to federated GNNs](#3-detection-upgrades-from-pagerank-to-federated-gnns)
4. [Scaling the system](#4-scaling-the-system)
5. [Privacy budget & governance at scale](#5-privacy-budget--governance-at-scale)
6. [A real-world deployment architecture](#6-a-real-world-deployment-architecture)
7. [Regulatory & legal scaffolding](#7-regulatory--legal-scaffolding)
8. [Productionization & MLOps](#8-productionization--mlops)
9. [Broader applications beyond banking](#9-broader-applications-beyond-banking)
10. [Standards & ecosystem to track](#10-standards--ecosystem-to-track)
11. [A phased roadmap](#11-a-phased-roadmap)
12. [Open problems & risks](#12-open-problems--risks)
13. [References](#13-references)

---

## 1. The framing: prototype → pilot → production

Today the system is a **single-process simulation of a coordinator** with an
honest-but-curious threat model. The journey to production is three leaps:

```mermaid
flowchart LR
    A["Prototype (now)\nsimulated coordinator\nhonest-but-curious\nSQLite · Paillier · OpenDP"]
    B["Pilot\n2-5 real bank nodes\nMPC for PSI\nthreshold HE\ngraph DB + streaming"]
    C["Production consortium\nN banks · HSM key mgmt\nmalicious-secure MPC\nfederated GNNs\nregulator integration"]
    A --> B --> C
```

The COSMIC and TMNL deployments (see [notes §2](notes.md#2-the-real-world-problem))
show the **coordinator-utility** shape is viable in production today; what
changes between leaps is the *strength* of the cryptography and the *scale* of
the data plane, not the architecture.

---

## 2. Cryptographic hardening

### 2.1 From simulated PSI to real multi-party computation

The `PSIEngine` protocol already abstracts entity resolution. The upgrades:

- **Distributed ECDH-PSI** — move blinding to each bank's node (it never leaves
  the bank), so the coordinator only ever sees doubly-blinded points. The math is
  unchanged from `EcdhPsiEngine`; the *deployment topology* changes.
- **Malicious-secure MPC** — a `MpSpdzEngine` adapter bridging to
  [MP-SPDZ](https://github.com/data61/MP-SPDZ) defends against parties that
  deviate from the protocol, not just curious ones. Recent work makes this
  practical: SPDZ-compatible oblivious-PRF **circuit-PSI** with malicious security
  ([PoPETs 2025](https://petsymposium.org/popets/2025/popets-2025-0082.php),
  [ePrint 2024/789](https://eprint.iacr.org/2024/789)).
- **Unbalanced & fuzzy PSI** — for the realistic case where banks differ wildly
  in size, [PEPSI](https://arxiv.org/pdf/2310.14565) (unbalanced setting) and
  fuzzy/circuit-PSI variants let the cross-bank fuzzy match happen *inside* the
  secure computation rather than leaking blocking text. This closes the honest
  limitation in [notes §13](notes.md#13-honest-limitations).
- **Authenticated PSI** — Merkle-tree-based integrity
  ([arXiv:2506.04647](https://arxiv.org/pdf/2506.04647)) so a bank cannot silently
  inject fake intersection members.

### 2.2 Production homomorphic encryption

`HEBackend` already isolates the crypto. Swap the demo Paillier/CKKS for:

- **OpenFHE / Lattigo multi-party CKKS** — as of 2025 these are the two libraries
  with robust **multi-party FHE** support, including **threshold decryption** so
  no single party (not even the coordinator) can decrypt alone
  ([landscape survey](https://fenbushi.vc/2025/08/29/the-landscape-of-multi-party-fully-homomorphic-encryption/)).
  This turns invariant I4 from "trust the key-holder" into "no single party can
  decrypt," a categorical strengthening.
- **GPU/hardware acceleration** — CKKS bootstrapping and NTT are the bottleneck;
  GPU backends and emerging FHE accelerators make per-edge encrypted arithmetic
  affordable at consortium scale.
- **Post-quantum posture** — lattice HE (CKKS/BFV) is already PQ-friendly; pair
  with PQ-secure transport and signatures. See post-quantum federated graph AML,
  [FedGraph-VASP, arXiv:2601.17935](https://arxiv.org/pdf/2601.17935).

### 2.3 Verifiability

Add zero-knowledge proofs that a bank's contribution is well-formed (valid
tokens, in-range weights) without revealing it, and verifiable computation so the
coordinator can prove it ran propagation honestly — moving toward
*verifiable* federated learning
([arXiv:2604.23437](https://arxiv.org/html/2604.23437)).

---

## 3. Detection upgrades: from PageRank to federated GNNs

`PropagationEngine` covers PageRank + diffusion today. A `GnnPropagationEngine`
implements the same interface (graph + seeds → per-node scores) and feeds the
same HE/DP layers unchanged:

- **Graph neural networks** — GraphSAGE / GAT learn fraud patterns from structure
  and features instead of relying on hand-tuned diffusion. (Survey:
  [arXiv:2411.05815](https://arxiv.org/abs/2411.05815);
  [GraphSAGE](https://arxiv.org/abs/1706.02216);
  [GAT](https://arxiv.org/abs/1710.10903).)
- **Federated training** — the natural consortium fit: each bank trains on its
  local subgraph and shares only **encrypted gradients**, never raw data. 2025
  results report consortium-wide detection lifts of 18–34 % and large false-
  positive reductions (e.g. [Alhasawi 2025](https://onlinelibrary.wiley.com/doi/full/10.1002/spy2.70099)),
  with frameworks like **FedFraud** and **Starlit**
  ([arXiv:2401.10765](https://arxiv.org/pdf/2401.10765)) targeting exactly this
  setting. Trust-aware aggregation guards against poisoned updates.
- **Temporal / dynamic graphs** — transactions are a stream; dynamic GNNs and
  **federated stream analytics** detect mule chains as they form rather than in
  nightly batches.
- **GenAI-aware adversaries** — fraudsters now use generative models for
  synthetic identities; the detection side must co-evolve
  ([arXiv:2410.09066](https://arxiv.org/pdf/2410.09066)).

---

## 4. Scaling the system

The repository interfaces are storage- and compute-agnostic, so scaling is
internal.

### 4.1 Data plane

| Concern | Prototype | Production direction |
| --- | --- | --- |
| Relational store | SQLite (WAL) | partitioned SQLite → Postgres/columnar for the relational source of truth |
| Graph | NetworkX in RAM | `igraph`/`graph-tool` → distributed graph DB (e.g. property-graph store) when the graph outgrows a node |
| Ingest | synchronous batches | **streaming** via Kafka/Flink; each transaction is an event, resolution is incremental |
| Resolution | full re-resolve | incremental union-find on new tokens only; LSH blocking with bounded candidate budgets; logged truncation (no silent caps) |
| Compute | one process | horizontal workers for PSI/HE; GPU pools for FHE and GNN |

### 4.2 Why the prototype's choices still hold

The "SQLite-first, graph-is-derived" decision survives scaling: the
relational tables remain the source of truth, and the graph engine is a swappable
adapter. A different relational engine or graph store is *only ever a new
repository behind the same interface* — never a service rewrite.

---

## 5. Privacy budget & governance at scale

The `PrivacyAccountant` is already keyed by consumer. Extensions:

- **Tighter composition** — move from zCDP to **Rényi DP** or numeric **privacy
  loss distributions (PLD)** for less pessimistic budgets under heavy querying.
- **SQL-level DP** — [Tumult Analytics](https://arxiv.org/pdf/2212.04133) or
  SmartNoise behind the `DPMechanism` seam for analyst-facing differentially-
  private queries with automatic sensitivity tracking.
- **Budget policy** — per-consumer caps, scheduled refills, role-based ε
  allocation, and a "budget marketplace" where high-value investigations spend
  more. The persisted ledger (invariant I3) is the foundation.
- **Auditability** — the existing `audit_entries` table grows into a tamper-
  evident log (hash-chained / append-only) for regulator inspection of every
  decrypt and DP release.

---

## 6. A real-world deployment architecture

```mermaid
flowchart TB
    subgraph BankA["Bank A node (on-prem / VPC)"]
        A1["local tokenizer + blinder"]
        A2["HSM key share"]
    end
    subgraph BankB["Bank B node"]
        B1["local tokenizer + blinder"]
        B2["HSM key share"]
    end
    subgraph BankC["Bank C node"]
        C1["local tokenizer + blinder"]
        C2["HSM key share"]
    end
    subgraph Coord["Consortium coordinator"]
        CO1["MPC orchestrator (PSI / circuit-PSI)"]
        CO2["anonymous graph + encrypted attrs"]
        CO3["federated GNN aggregator"]
        CO4["DP analytics + budget ledger"]
        CO5["append-only audit log"]
    end
    Reg["Regulator / FIU\n(DP reports, audit access)"]
    A1 -- blinded points --> CO1
    B1 -- blinded points --> CO1
    C1 -- blinded points --> CO1
    A2 -. threshold decrypt .- CO2
    B2 -. threshold decrypt .- CO2
    C2 -. threshold decrypt .- CO2
    CO3 <-- encrypted gradients --> BankA
    CO3 <-- encrypted gradients --> BankB
    CO4 --> Reg
    CO5 --> Reg
```

Key differences from the prototype:

- **Banks run their own nodes.** Tokenization, blinding, and local model training
  happen inside each bank's trust boundary; only blinded points and encrypted
  gradients leave.
- **Threshold key management.** HE keys are split across banks via an HSM-backed
  threshold scheme — no single party can decrypt (strengthens I4 to a
  cryptographic guarantee).
- **Regulator as a first-class consumer.** Financial Intelligence Units receive
  DP-protected reports and have audit-log access, matching the COSMIC model where
  the regulator (MAS) co-operates the platform.

---

## 7. Regulatory & legal scaffolding

PETs are necessary but not sufficient — deployment is as much legal as technical.

- **Legal basis (GDPR).** Cross-bank processing needs a lawful basis — typically
  *legal obligation* (AML duty) or *substantial public interest*; PETs make the
  *necessity & proportionality* test defensible by minimizing data exposure.
- **FATF alignment.** FATF explicitly holds that AML/CFT and data-protection goals
  are reconcilable and encourages PET-enabled private-sector information sharing
  ([guidance](https://www.fatf-gafi.org/en/publications/Digitaltransformation/Partnering-in-the-fight-against-financial-crime.html)).
  The FATF **Travel Rule** is a concrete near-term PET use case (sharing
  originator/beneficiary data without over-disclosure).
- **Jurisdictional data residency.** India's **DPDP Act 2023**, GDPR, CCPA, and
  Singapore's PDPA differ on cross-border transfer; the architecture's "raw data
  never leaves the bank" property is the cleanest way to satisfy all of them at
  once.
- **Survey grounding.** *Privacy Technologies for Financial Intelligence*
  ([arXiv:2408.09935](https://arxiv.org/pdf/2408.09935)) maps the PET-to-regulation
  landscape in depth.

---

## 8. Productionization & MLOps

- **Observability** — structured logs already exist; add metrics (resolution
  rate, PSI latency, budget burn-down) and tracing across bank nodes.
- **Model lifecycle** — registry, versioning, and drift monitoring for the GNN;
  champion/challenger evaluation against held-out labeled fraud.
- **Adversarial robustness & red-teaming** — test against poisoning of federated
  updates, evasion via near-duplicate splitting, and membership-inference on DP
  releases; tune ε accordingly.
- **Reproducibility** — the file-based seed datasets and fixed RNG already give a
  golden, version-pinnable corpus for CI and regression.
- **Schema evolution** — graduate from prune-and-reseed to Alembic migrations once
  the schema stabilizes.

---

## 9. Broader applications beyond banking

The same PSI + HE + DP + graph pattern generalizes wherever **mutually
distrustful parties hold fragments of one network they cannot pool**:

- **Insurance fraud** — shared claims rings across insurers.
- **Telco / SIM-swap & subscription fraud** — shared device/identity graphs.
- **Healthcare** — privacy-preserving cohort discovery and rare-disease linkage
  across hospitals.
- **Ad measurement / attribution** — PSI is already the backbone of private
  conversion measurement.
- **Cyber-threat intelligence** — privacy-preserving IOC sharing across orgs
  ([secure threat-intel framework, arXiv:2209.02676](https://arxiv.org/pdf/2209.02676)).
- **Supply-chain & trade finance** — detecting duplicate-invoice and
  circular-trade fraud across banks (a COSMIC focus area).
- **Public health** — the US–UK PETs Prize Challenge ran exactly two tracks,
  financial crime and pandemic forecasting, underscoring the cross-domain reach.

---

## 10. Standards & ecosystem to track

- **NIST** — Privacy-Enhancing Cryptography project and the
  [WPEC workshops](https://csrc.nist.gov/events/2024/wpec2024) (threshold crypto,
  PSI, MPC).
- **OpenMined** — open-source PSI/PET tooling and the broader PET community.
- **UN PET Lab** and the **US–UK PETs Prize Challenge** — public-sector pilots
  that legitimized the financial-crime use case.
- **Library maturity** — OpenFHE & Lattigo for multi-party FHE; MP-SPDZ for
  malicious-secure MPC; OpenDP/Tumult/SmartNoise for DP. Most MP-FHE is still
  research-grade as of 2025, so track release maturity before relying on it.

---

## 11. A phased roadmap

| Phase | Goal | Key additions |
| --- | --- | --- |
| **P-A · Distributed pilot** | 2–3 real bank nodes | move blinding bank-side; threshold HE; mutual TLS + PQ transport |
| **P-B · Scale the data plane** | 10⁶–10⁸ records | streaming ingest; incremental resolution; graph DB; GPU FHE |
| **P-C · Learned detection** | beat diffusion baselines | federated GNN; temporal graphs; drift monitoring |
| **P-D · Malicious security** | survive deviating parties | MP-SPDZ / circuit-PSI; verifiable computation; ZK well-formedness |
| **P-E · Regulator integration** | sanctioned operation | DP report pipeline to FIU; tamper-evident audit; legal-basis sign-off |

Each phase keeps the layer boundaries and swaps adapters — the prototype's whole
point.

---

## 12. Open problems & risks

- **Privacy/utility frontier** — too much DP noise hides real fraud; too little
  leaks population statistics. Needs principled, query-aware ε budgeting.
- **Fuzzy matching under MPC** — efficient, *private* near-duplicate linkage at
  scale is still an active research area.
- **Collusion & key custody** — threshold schemes assume a non-colluding
  majority; governance must make that real.
- **Standardization gap** — the lack of unified federated-learning/PSI protocols
  across institutions is repeatedly cited as the top blocker to interoperability.
- **Privacy theatre** — the cardinal risk: claiming guarantees the system doesn't
  deliver. The prototype's explicit threat model, enforced invariants, and honest
  "simulated MPC" labeling are the template to carry forward.

---

## 13. References

**Cryptography & PETs**
- Multi-party FHE landscape — [Fenbushi survey, 2025](https://fenbushi.vc/2025/08/29/the-landscape-of-multi-party-fully-homomorphic-encryption/) · [OpenFHE](https://www.openfhe.org/) · [Lattigo](https://github.com/tuneinsight/lattigo)
- Malicious circuit-PSI — [PoPETs 2025](https://petsymposium.org/popets/2025/popets-2025-0082.php) · [ePrint 2024/789](https://eprint.iacr.org/2024/789)
- Unbalanced PSI — [PEPSI, arXiv:2310.14565](https://arxiv.org/pdf/2310.14565) · authenticated PSI [arXiv:2506.04647](https://arxiv.org/pdf/2506.04647)
- MPC — [MP-SPDZ](https://github.com/data61/MP-SPDZ) · [NIST WPEC 2024](https://csrc.nist.gov/events/2024/wpec2024)

**Federated detection**
- [Alhasawi 2025 (federated, trustworthy fraud detection)](https://onlinelibrary.wiley.com/doi/full/10.1002/spy2.70099) · [Starlit, arXiv:2401.10765](https://arxiv.org/pdf/2401.10765) · [verifiable cross-institution FL, arXiv:2604.23437](https://arxiv.org/html/2604.23437)
- [GNN fraud survey, arXiv:2411.05815](https://arxiv.org/abs/2411.05815) · [GraphSAGE](https://arxiv.org/abs/1706.02216) · [GAT](https://arxiv.org/abs/1710.10903)
- Post-quantum federated AML — [FedGraph-VASP, arXiv:2601.17935](https://arxiv.org/pdf/2601.17935) · GenAI adversaries [arXiv:2410.09066](https://arxiv.org/pdf/2410.09066)

**Real-world & regulation**
- [COSMIC (MAS Singapore)](https://fintechnews.sg/93934/security/cosmic-platform-goes-live-in-singapore-to-combat-financial-crime/) · [FATF — Partnering in the Fight Against Financial Crime](https://www.fatf-gafi.org/en/publications/Digitaltransformation/Partnering-in-the-fight-against-financial-crime.html) · [FATF — Private Sector Information Sharing (2017)](https://www.fatf-gafi.org/en/publications/Fatfgeneral/Guidance-information-sharing.html)
- [Privacy Technologies for Financial Intelligence (survey), arXiv:2408.09935](https://arxiv.org/pdf/2408.09935) · collaborative AML with FHE graph ML — [Springer](https://link.springer.com/chapter/10.1007/978-3-031-80408-3_6)
- Secure threat-intelligence sharing — [arXiv:2209.02676](https://arxiv.org/pdf/2209.02676)

**DP at scale**
- [Tumult Analytics, arXiv:2212.04133](https://arxiv.org/pdf/2212.04133) · [OpenDP](https://github.com/opendp/opendp) · Rényi DP (Mironov, 2017)

> Back to the design: [`notes.md`](notes.md)
