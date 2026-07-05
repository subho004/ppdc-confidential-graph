# Project Notes — Privacy-Preserving Financial Data Consortium

> A deep, self-contained reference for this project. It explains *what* was
> built, *why* each cryptographic and graph technique was chosen, *how* the
> pieces fit together, and *where* the research behind them comes from. It is
> meant to be read by an engineer or reviewer who wants the full picture without
> reading the source first. See [`future.md`](future.md) for the road ahead.

**Status:** working first-level prototype · **Stack:** Python 3.14 · FastAPI · SQLite · NetworkX · Paillier/CKKS HE · OpenDP

---

## Table of contents

1. [What this is, in one paragraph](#1-what-this-is-in-one-paragraph)
2. [The real-world problem](#2-the-real-world-problem)
3. [Threat model &amp; the four invariants](#3-threat-model--the-four-invariants)
4. [System architecture](#4-system-architecture)
5. [End-to-end data flow](#5-end-to-end-data-flow)
6. [The engine layer in depth (the algorithms)](#6-the-engine-layer-in-depth-the-algorithms)
7. [Data model &amp; persistence](#7-data-model--persistence)
8. [API surface](#8-api-surface)
9. [Synthetic data, seeding &amp; validation](#9-synthetic-data-seeding--validation)
10. [Frontend](#10-frontend)
11. [Engineering practices](#11-engineering-practices)
12. [Dependency reality on Python 3.14](#12-dependency-reality-on-python-314)
13. [Honest limitations](#13-honest-limitations)
14. [References](#14-references)

---

## 1. What this is, in one paragraph

Multiple banks each hold fragments of the same fraud picture — a mule account at
bank A shares a phone number with a defaulter at bank B and an address with a
shell company at bank C — but they **cannot legally pool raw customer data**.
This project is a runnable demonstration of how they could nonetheless build a
**shared, anonymous fraud graph** and act on it. Banks contribute only
**tokenized** identifiers; a coordinator links them with **Private Set
Intersection (PSI)** and **fuzzy record linkage**, assigns each real person a
single **anonymous global ID**, encrypts every risk attribute under
**homomorphic encryption (HE)**, propagates fraud risk across the graph, and
releases only **differentially-private (DP)** aggregates — with a real privacy
budget that refuses queries once spent. No raw PAN, Aadhaar, phone, email, name,
or address ever lands in the consortium store.

---

## 2. The real-world problem

Financial crime is a network phenomenon, but data is siloed. A 2023 estimate
puts laundered money at 2–5 % of global GDP, and single-institution monitoring
misses the cross-institution structure that defines mule networks, synthetic
identities, and fraud rings. The tension is structural:

- **AML/CFT law** (the [FATF 40 Recommendations](https://www.fatf-gafi.org/en/the-fatf/fatf-recommendations.html))
  pushes institutions to detect and report cross-border criminal flows.
- **Data-protection law** (GDPR, India's DPDP Act 2023, CCPA) restricts pooling
  personal data; GDPR permits processing only under a finite set of legal bases
  (consent, legal obligation, legitimate interest, public-interest task).

FATF itself frames these as reconcilable, not mutually exclusive, in
[*Partnering in the Fight Against Financial Crime: Data Protection, Technology
and Private Sector Information Sharing*](https://www.fatf-gafi.org/en/publications/Digitaltransformation/Partnering-in-the-fight-against-financial-crime.html)
and the earlier [*Private Sector Information Sharing* guidance (2017)](https://www.fatf-gafi.org/en/publications/Fatfgeneral/Guidance-information-sharing.html).
**Privacy-Enhancing Technologies (PETs)** are the bridge, and they are already
going live in production:

- **COSMIC** (Collaborative Sharing of Money Laundering/TF Information & Cases) —
  a platform co-built by the Monetary Authority of Singapore and six major banks
  (DBS, OCBC, UOB, Citibank, HSBC, Standard Chartered), live since 2024, for
  secure sharing of information on suspicious accounts.
  [[ref]](https://fintechnews.sg/93934/security/cosmic-platform-goes-live-in-singapore-to-combat-financial-crime/)
- **TMNL** (Transactie Monitoring Nederland) — a joint transaction-monitoring
  utility formed by five Dutch banks.
- **Mastercard × Singapore** — a homomorphic-encryption pilot for financial-crime
  information sharing.

This prototype is a teaching/research model of exactly that pattern: the
*coordinator* architecture COSMIC uses, with the *PET stack* (PSI + HE + DP) made
concrete and inspectable.

---

## 3. Threat model & the four invariants

**Adversary model:** *honest-but-curious* — every party follows the protocol but
tries to learn whatever it can from what it legitimately observes. This is the
standard, defensible assumption for a research demo and is exactly what
PSI + HE + DP defend against. Malicious-adversary security (active tampering) is
a documented future upgrade (MP-SPDZ), not in scope here.

| Actor                   | May see                                                        | Must**not** see                                              |
| ----------------------- | -------------------------------------------------------------- | ------------------------------------------------------------------ |
| **Bank node**     | its own raw records; its own decryption shares                 | other banks' raw PII or non-overlapping identities                 |
| **Coordinator**   | blinded PSI tokens, anonymous IDs, ciphertexts, edge structure | any raw PII; HE plaintexts (only authorized, decrypted aggregates) |
| **Analyst / API** | DP-noised aggregates; authorized per-entity decisions          | raw PII; un-noised population statistics; budget internals         |

The design compiles this table into **four invariants** enforced in code and
asserted in tests (`tests/test_api.py`):

- **I1 — No raw PII at rest.** No store contains raw PAN/Aadhaar/phone/email/
  name/address. Only salted HMAC tokens, blinded points, ciphertexts, and
  anonymous UUIDs. *Enforced:* the ingest schema rejects non-token payloads
  (`app/schemas/consortium.py`); a test scans stored columns for PII shapes.
- **I2 — Labels are quarantined.** Ground-truth fraud labels exist only in
  `demo/` and are read only by `demo/validation.py`, never by the live path.
- **I3 — Privacy budget is real.** Every DP query debits a *persisted* ε/ρ
  ledger; an exhausted budget returns `429`. A budget that reset on reboot would
  not be a budget.
- **I4 — Keys never leak.** HE plaintext is recoverable only by the key-holder
  service; keys live in `data/keys/`, never in a table or an API response.

---

## 4. System architecture

### 4.1 Layered design

The codebase follows the project's engineering guide (layered FastAPI, SOLID,
typed, class-based services/repos) and adds **one** structural layer — `engines/`
— for pure cryptographic and graph computation, which is neither business
orchestration (services) nor state access (repositories).

```mermaid
flowchart TD
    R["routes — app/api/v1/*\nvalidate → call service → envelope"]
    S["services — app/services/*\norchestrate use-cases, own engines via injected deps"]
    E["engines — app/engines/*\nPURE algorithms: PSI · resolution · HE · DP · graph"]
    P["repositories — app/repositories/*\nSQLite access + in-memory graph singleton"]
    M["models / schemas\nSQLAlchemy ORM · Pydantic DTOs"]
    R --> S --> E
    S --> P --> M
    E -. depends only on .-> U["utils + schemas"]
```

**Why a separate engine layer?** Cryptography and graph algorithms are pure,
stateless, heavily-tested computation. Isolating them keeps services thin
(Single Responsibility), makes the algorithms trivially unit-testable with no
DB, and — crucially — makes every "future enhancement" a *new adapter behind an
existing `Protocol`*, never a rewrite (Open/Closed + Dependency Inversion).

### 4.2 Dependency injection & the adapter seams

Every engine is a `typing.Protocol`. Concrete adapters are built once as process
singletons and injected via FastAPI `Depends()` providers in `app/api/deps.py`:

| Protocol              | Demo adapter (now)                                          | Production adapter (future)                         |
| --------------------- | ----------------------------------------------------------- | --------------------------------------------------- |
| `PSIEngine`         | `EcdhPsiEngine`, `HmacPsiEngine`                        | MP-SPDZ / circuit-PSI                               |
| `HEBackend`         | `PaillierHEBackend`, `CkksHEBackend`, `NullHEBackend` | OpenFHE / Lattigo multi-party CKKS                  |
| `DPMechanism`       | `OpenDpMechanism`                                         | Tumult Analytics / SmartNoise                       |
| `PropagationEngine` | `PageRankPropagation`, `DiffusionPropagation`           | `GnnPropagationEngine` (GraphSAGE/GAT, federated) |

Swapping a backend = registering a different provider in `deps.py`. **No service
changes.** This is the single most important design property of the codebase.

```mermaid
classDiagram
    class HEBackend {
        <<Protocol>>
        +encrypt(float) bytes
        +add(bytes, bytes) bytes
        +mul_plain(bytes, float) bytes
        +decrypt(bytes) float
    }
    class PaillierHEBackend
    class CkksHEBackend
    class NullHEBackend
    HEBackend <|.. PaillierHEBackend : now (3.14 default)
    HEBackend <|.. CkksHEBackend : when wheel present
    HEBackend <|.. NullHEBackend : tests
    class PSIEngine {
        <<Protocol>>
        +intersect(party_items) groups
    }
    class EcdhPsiEngine
    class HmacPsiEngine
    PSIEngine <|.. EcdhPsiEngine : strong
    PSIEngine <|.. HmacPsiEngine : simple
    class FraudService
    FraudService --> HEBackend : injected
    FraudService --> PropagationEngine : injected
    class PropagationEngine {
        <<Protocol>>
        +propagate(graph, seeds) scores
    }
    PropagationEngine <|.. PageRankPropagation
    PropagationEngine <|.. DiffusionPropagation
    PropagationEngine <|.. GnnPropagationEngine : future
```

> Services depend on the **Protocol**, never a concrete class (Dependency
> Inversion). Adding the dashed "future" adapters is the entire cost of every
> production upgrade in [`future.md`](future.md).

---

## 5. End-to-end data flow

```mermaid
sequenceDiagram
    participant Bank as "Bank (local)"
    participant API as "Coordinator API"
    participant Ingest as "IngestService"
    participant Res as "ResolutionService"
    participant Graph as "Graph + HE"
    participant Fraud as "FraudService"
    participant DP as "AnalyticsService"

    Bank->>Bank: Normalize + HMAC-tokenize PII locally
    Bank->>API: POST /banks/{id}/contributions (tokens only)
    API->>Ingest: Create batch&#59; one anonymous identity per record
    Ingest->>Graph: Encrypt zero risk (HE) and store blinded tokens

    Bank->>API: POST /entities/resolve
    API->>Res: PSI(tokens) → union-find → merge components
    Res->>Graph: Rehydrate MultiDiGraph from SQLite

    Bank->>API: POST /fraud/reports
    Bank->>API: POST /fraud/propagation/run
    API->>Fraud: Seed reports, run PPR diffusion over graph
    Fraud->>Graph: Write encrypted per-node risk

    API->>DP: GET /analytics/summary (debits ε budget)
    DP-->>API: Laplace-noised aggregate (or 429 if exhausted)
```

The seven canonical stages map 1:1 onto services: **seed → contribute (PSI
ingest) → resolve → graph → encrypt → propagate → DP analytics.**

---

## 6. The engine layer in depth (the algorithms)

This is the "algorithmically strong" core. Each subsection gives the intuition,
the math, the code path, and the citation.

```mermaid
mindmap
  root((Engine layer))
    PSI
      ECDH double-blind
      HMAC exact
    Resolution
      MinHash signatures
      LSH banding
      Union-find
    HE
      Paillier additive
      CKKS approximate
      Null tests
    DP
      Laplace / Gaussian
      zCDP accountant
    Graph
      Personalized PageRank
      Weighted diffusion
```

Each technique ships as a *demo adapter now* and a *production adapter later*
behind the same `Protocol`. Roughly where they sit on strength vs. cost:

```mermaid
quadrantChart
    title PET adapters — privacy strength vs. operational cost
    x-axis "Low cost / simple" --> "High cost / complex"
    y-axis "Weaker privacy" --> "Stronger privacy"
    quadrant-1 "Production targets"
    quadrant-2 "Sweet spot (demo)"
    quadrant-3 "Tests only"
    quadrant-4 "Heavy, situational"
    "Null HE": [0.12, 0.08]
    "HMAC PSI": [0.18, 0.42]
    "Paillier HE": [0.45, 0.62]
    "ECDH PSI": [0.5, 0.7]
    "OpenDP + zCDP": [0.4, 0.66]
    "CKKS / OpenFHE": [0.78, 0.8]
    "MP-SPDZ MPC": [0.9, 0.92]
```

### 6.1 Private entity resolution

Resolution answers: *which records, across banks, are the same real-world
entity?* — without revealing the underlying identifiers. It is a two-stage
pipeline feeding a union-find.

#### Stage A — exact-match PSI (`app/engines/psi/`)

For deterministic identifiers (PAN, Aadhaar, normalized phone/email), two
adapters produce the **same match set** by design:

- **`HmacPsiEngine`** — banks already tokenize locally with a shared-by-protocol
  HMAC-SHA256 key, so equal values yield equal tokens; intersection is exact
  grouping on the token. Trivially simple.
- **`EcdhPsiEngine`** — the strong adapter. It demonstrates PSI **without** a
  shared key, using commutative Diffie-Hellman double-blinding over the
  [RFC 3526](https://www.rfc-editor.org/rfc/rfc3526) 2048-bit MODP group:

  $$
  H(x)^{a} \bmod p \quad\text{then}\quad \big(H(x)^{a}\big)^{b} = \big(H(x)^{b}\big)^{a} \bmod p
  $$

  Each party blinds with its *own* secret exponent; the coordinator re-blinds
  with the other parties' secrets. Two items collide at the same group element
  **iff** their underlying tokens were equal — and no party ever sees a raw
  value. Squaring the hash maps any token into the prime-order subgroup of
  quadratic residues. This mirrors the [OpenMined/PSI](https://github.com/OpenMined/PSI)
  (ECDH + Bloom) design and [IETF draft-wang-ppm-ecdh-psi](https://datatracker.ietf.org/doc/html/draft-wang-ppm-ecdh-psi-01).
  Foundational PSI: Meadows (1986), Huberman–Franklin–Hogg (1999).

```mermaid
sequenceDiagram
    participant A as "Bank A (secret a)"
    participant C as "Coordinator"
    participant B as "Bank B (secret b)"
    Note over A,B: x = same real identifier, never revealed
    A->>C: H(x)^a   (blinded with a)
    B->>C: H(x)^b   (blinded with b)
    C->>C: re-blind: (H(x)^a)^b  and  (H(x)^b)^a
    Note over C: equal iff x_A == x_B  ->  link A <-> B
```

#### Stage B — fuzzy linkage: MinHash + LSH (`app/engines/resolution/minhash_lsh.py`)

Real fraud uses near-duplicates ("Jon Smith" vs "John Smith", address typos).
Exact tokens miss these, so non-exact attributes are shingled into *k*-grams and
compared by estimated Jaccard similarity:

1. **MinHash** signatures — for each of *L* `mmh3`-seeded permutations, keep the
   minimum shingle hash. The fraction of equal signature positions is an
   unbiased estimate of Jaccard similarity. (Broder, *On the Resemblance and
   Containment of Documents*, 1997.)
2. **LSH banding** — split the signature into *b* bands of *r* rows; any pair
   sharing an identical band is a candidate. This makes near-duplicate detection
   **sub-quadratic** instead of O(n²). (Indyk–Motwani, STOC 1998; Leskovec et
   al., *Mining of Massive Datasets*, ch. 3.) See also private record linkage
   via LSH+PSI, [arXiv:2203.14284](https://arxiv.org/pdf/2203.14284).

```mermaid
flowchart LR
    T["'Jon Smith, 12 Baker St'"] --> SH["k-gram shingles"]
    SH --> MH["MinHash signature\n(L permutations)"]
    MH --> B1["band 1"]
    MH --> B2["band 2"]
    MH --> B3["… band b"]
    B1 --> BK["bucket"]
    B2 --> BK
    B3 --> BK
    BK -->|shared band ⇒ candidate| CMP["compare only\nwithin-bucket pairs"]
    CMP -->|Jaccard ≥ τ| LINK["fuzzy link"]
```

#### Consolidation — union-find (`app/engines/resolution/union_find.py`)

All links (exact + fuzzy) feed a **disjoint-set union** with path compression and
union-by-rank, giving near-linear O(α(n)) consolidation. Each connected component
becomes one real-world entity and is assigned a single random anonymous UUID.
(Tarjan, *Efficiency of a Good but Not Linear Set Union Algorithm*, JACM 1975.)
`ResolutionService` then repoints links/edges to a canonical id, prunes the rest,
and rehydrates the graph — idempotent and incremental.

> **Strength comes from composition:** PSI (no disclosure) + LSH (sub-quadratic
> blocking) + union-find (near-linear consolidation). Each is a named, citable
> technique with the right asymptotics.

```mermaid
flowchart LR
    subgraph before["Before — per-bank local identities"]
        A1["A:cust1\n(phone X)"]
        B1["B:cust9\n(phone X)"]
        C1["C:cust3\n(addr Y)"]
        B2["B:cust9\n(addr Y)"]
    end
    A1 -. PSI: shared phone .- B1
    B1 -. LSH: shared addr .- C1
    before --> UF["union-find\n(connected components)"]
    UF --> after
    subgraph after["After — one anonymous global ID"]
        G["anon-UUID\ncomponent_size = 3\nencrypted risk attrs"]
    end
```

The whole component collapses to a single anonymous UUID; links and edges are
repointed to it and the redundant identities pruned.

### 6.2 Homomorphic encryption of risk (`app/engines/he/`)

Every risk attribute (`risk_score`, `exposure`, edge weight) is encrypted, and
propagation does its arithmetic **on ciphertext**. The operation set needed is
**additive homomorphism + plaintext-scalar multiply** — `enc(a)+enc(b)` and
`k·enc(a)` — which both backends provide:

- **Paillier** (`PaillierHEBackend`, via Data61 [`phe`](https://github.com/data61/python-paillier)) —
  additively homomorphic by construction; the default on Python 3.14.
  (Paillier, *Public-Key Cryptosystems Based on Composite Degree Residuosity
  Classes*, EUROCRYPT 1999.)
- **CKKS** (`CkksHEBackend`, via [TenSEAL](https://github.com/OpenMined/TenSEAL)) —
  approximate arithmetic over reals; the natural fit for risk scores, activated
  automatically when a wheel is available. (Cheon–Kim–Kim–Song, *Homomorphic
  Encryption for Arithmetic of Approximate Numbers*, ASIACRYPT 2017.)
- **Null** (`NullHEBackend`) — plaintext stand-in for fast tests and bootability.

Decryption happens **only** in the `KeyHolder` (invariant I4), which persists keys
to `data/keys/` so ciphertexts survive restarts. Ciphertexts cross every boundary
as opaque `bytes` and serialize straight into SQLite `LargeBinary` columns.

```mermaid
flowchart TD
    N1["neighbor risk\nenc(r1)"] --> SUM["Σ on ciphertext\nenc(r1)+enc(r2)+…"]
    N2["enc(r2)"] --> SUM
    N3["enc(r3)"] --> SUM
    SUM --> SCALE["k · enc(Σ)\n(plaintext-scalar mul)"]
    SCALE --> STORE["store enc(score)\nin anonymous_identities.risk_ct"]
    STORE -->|authorized query only| KH{{"KeyHolder\n(holds secret key)"}}
    KH --> OUT["decrypted risk\n(audit-logged)"]
    STORE -. coordinator never sees plaintext .-> X["✗ no decrypt path"]
    style KH fill:#fde,stroke:#b36
```

### 6.3 Differential privacy + budget accounting (`app/engines/dp/`)

Shared analytics never leave un-noised. The split (per the policy in
`AnalyticsService`):

- **Operational** per-entity decisions (authorized risk lookup) return exact,
  access-logged values.
- **Shared analytics** (counts, regional stats) always pass through DP.

**Mechanisms** (`OpenDpMechanism`, via [OpenDP](https://github.com/opendp/opendp))
add Laplace noise sized to Δ/ε for counts and Gaussian noise calibrated to
(ε, δ) for real aggregates. (Dwork–Roth, *The Algorithmic Foundations of
Differential Privacy*, 2014; Dwork et al., *Calibrating Noise to Sensitivity*,
TCC 2006.)

**The accountant is the piece libraries don't give you** (`PrivacyAccountant`).
It composes queries under **zero-concentrated DP (zCDP)**: a query with parameter
ε contributes ρ = ε²/2, and ρ adds across queries. The ε cap is converted *once*
into a ρ budget by inverting

$$
\varepsilon = \rho + 2\sqrt{\rho \ln(1/\delta)} \;\Rightarrow\; \rho_{\text{cap}} = \big(\sqrt{\ln(1/\delta)+\varepsilon} - \sqrt{\ln(1/\delta)}\big)^2
$$

so enforcement is plain addition in ρ-space and ε is reserved for reporting.
When `rho_spent + rho_cost > rho_cap`, the query is refused with `429`
(invariant I3). (Bun–Steinke, *Concentrated Differential Privacy*, TCC 2016,
[arXiv:1605.02065](https://arxiv.org/abs/1605.02065).)

```mermaid
stateDiagram-v2
    [*] --> WithinBudget
    WithinBudget --> WithinBudget : query allowed\nρ_spent += ε²/2\nreturn noised aggregate
    WithinBudget --> Exhausted : ρ_spent + cost > ρ_cap
    Exhausted --> Exhausted : query refused (429)
    Exhausted --> WithinBudget : admin reset / refill
```

Illustrative burn-down for a consumer with ε-cap 5 spending ε = 0.5 per query
(reported ε grows super-linearly because zCDP→(ε,δ) conversion is conservative):

```mermaid
xychart-beta
    title "Privacy budget burn-down (ε-cap = 5)"
    x-axis "queries" [1, 2, 3, 4, 5, 6]
    y-axis "reported ε spent" 0 --> 6
    bar [1.6, 2.2, 2.7, 3.1, 3.5, 5.2]
    line [5, 5, 5, 5, 5, 5]
```

### 6.4 Fraud propagation (`app/engines/graph/`)

Two interoperable engines behind `PropagationEngine`, both seeded from filed
fraud reports and both writing **encrypted** scores back:

- **Personalized PageRank** (`PageRankPropagation`) — the seed vector is the set
  of flagged nodes; the random walk teleports back to seeds with damping α; the
  stationary distribution scores each node's *fraud proximity*. Edge
  `relationship_strength` is the transition weight. (Page–Brin–Motwani–Winograd,
  1999; Haveliwala, *Topic-Sensitive PageRank*, WWW 2002.)
- **Weighted BFS diffusion** (`DiffusionPropagation`) — risk spreads outward from
  each seed, decaying multiplicatively by edge strength × a per-hop decay, bounded
  by `max_hops`. Explainable, bounded-radius, and the source of the dashboard's
  hop-by-hop animation.

Both consume the NetworkX `MultiDiGraph` (heterogeneous typed nodes/edges) held in
the `graph_repo` singleton, which is *derived* state rebuilt from SQLite on
startup and after every resolve.

Diffusion intuition — risk decays by edge strength × per-hop decay (here
strength ≈ 0.9, decay = 0.6), so a seed's influence fades with distance:

```mermaid
flowchart LR
    S(("seed\n1.00")) -->|×0.9×0.6| H1(("hop 1\n≈0.54"))
    H1 -->|×0.9×0.6| H2(("hop 2\n≈0.29"))
    H2 -->|×0.9×0.6| H3(("hop 3\n≈0.16"))
    H3 -->|< ε threshold| STOP["pruned"]
    style S fill:#f85149,color:#fff
    style H1 fill:#fb8
    style H2 fill:#fd9
    style H3 fill:#ffe
```

---

## 7. Data model & persistence

**SQLite only**, file-backed at `data/consortium.db` (WAL, `foreign_keys=ON`,
busy-timeout). The graph is derived; SQLite is the source of truth.

```mermaid
erDiagram
    banks ||--o{ contribution_batches : has
    banks ||--o{ identity_bank_links : known_by
    banks ||--o{ blinded_tokens : submitted
    anonymous_identities ||--o{ identity_bank_links : groups
    contribution_batches ||--o{ blinded_tokens : contains
    contribution_batches ||--o{ edge_records : contains
    anonymous_identities {
        uuid id PK
        int component_size
        blob risk_ct "HE ciphertext"
        blob exposure_ct
    }
    blinded_tokens {
        uuid id PK
        string field
        string token "HMAC / blinded"
        string local_ref_token
    }
    edge_records {
        uuid id PK
        string src_id
        string dst_id
        float relationship_strength
        blob weight_ct
    }
    privacy_budget {
        string consumer
        float rho_spent
        float epsilon_cap
    }
```

Eleven tables in total (banks, contribution_batches, anonymous_identities,
identity_bank_links, blinded_tokens, edge_records, fraud_reports,
propagation_runs, pipeline_jobs, privacy_budget, audit_entries). Every column is
PII-free. All FKs cascade so pruning a bank cleanly removes its derived rows.
Schema is created via `Base.metadata.create_all` on startup; prototype-stage
schema changes are handled by prune-and-reseed rather than migrations (YAGNI —
Alembic is a documented later add).

**Persistence model:** the store survives restarts; the graph rehydrates; HE keys
and the privacy ledger persist. The dataset *files* (`demo/datasets/`) are the
durable seed — the DB is disposable and re-seedable.

---

## 8. API surface

32 endpoints under `/api/v1`, all using the `{status, message, data}` envelope
with pagination on lists. Grouped: **banks & contributions** (incl.
`simulate-contribution`, which tokenizes a raw record at the bank boundary so the
UI can act as a source), **entities** (resolve/list/profile/merge/split),
**graph**, **fraud & queries**, **analytics (DP)**, and **datasets/admin/demo**.
Full interactive docs render at `/docs`; a summary table is in the
[README](../README.md#api-reference-summary).

---

## 9. Synthetic data, seeding & validation

- **Generation** (`demo/synthetic_generator.py`) — Faker + NumPy produce realistic
  PAN/Aadhaar/phone/email/address, **plant cross-bank shared identities** (so PSI
  has something to resolve), wire intra-bank relationship edges, and inject named
  fraud scenarios (fraud rings, money mules, synthetic identities, …). A fixed RNG
  seed makes datasets reproducible.
- **Seeding** (`demo/seed_data.py` / `DatasetService.seed`) — reads each bank's
  local `customers.csv`, **HMAC-tokenizes in process**, and calls the *same*
  ingest path the API uses. Raw PII is consumed in memory and never stored (I1).
- **Validation** (`demo/validation.py`) — compares propagation output against
  `ground_truth.json` to report precision/recall/F1 over the *non-seed* fraud
  entities, proving the algorithm works without feeding labels into the live path
  (I2). Metrics are reported, never asserted to a brittle threshold.

The prune → re-seed cycle (CLI scripts or `/admin/prune` + `/datasets/seed`) lets
the same "world" be reconstructed at will — the prototype is built to keep
accepting data, not as a one-shot demo.

```mermaid
flowchart LR
    GEN["generate_datasets()\nFaker + NumPy"] --> F[("demo/datasets/\nbanks · customers ·\nrelationships · ground_truth")]
    F -->|local HMAC tokenize| ING["same ingest API"]
    ING --> DB[("SQLite\nPII-free")]
    F -->|prune keeps files| ING
    F -.->|labels only| VAL["validation.py\nprecision / recall / F1"]
    DB --> VAL
    style F fill:#eef
```

Planted fraud-scenario mix (the labels live only in `ground_truth.json`, I2):

```mermaid
pie showData
    title Injected fraud scenarios
    "FraudRing" : 30
    "MoneyMule" : 22
    "SyntheticIdentity" : 18
    "LoanDefaulter" : 12
    "StolenIdentity" : 10
    "Watchlist" : 8
```

---

## 10. Frontend

A single Bootstrap + Cytoscape.js page at `/ui/` (Franz et al., *Cytoscape.js*,
Bioinformatics 2016). It covers the whole loop: a **Bank Console** with an
**active-source dropdown** to simulate multiple banks as distinct input sources;
synthetic-data generation/seed/reset; fraud propagation with a hop-by-hop **risk
animation**; authorized risk lookup; and DP analytics that visibly exhaust the
budget. Screenshots are in [`../assets/`](../assets). The frontend never receives
raw PII because the backend has none to give.

---

## 11. Engineering practices

- **Strict layering** — routes never touch the DB; services never touch HTTP
  types; engines never import services/repos (acyclic).
- **Typed throughout** — `uv run mypy --explicit-package-bases .` is clean across
  the project; `Mapped[T]` ORM columns; Pydantic v2 DTOs suffixed by purpose.
- **Tested where it proves an invariant** — pure engine unit tests (PSI
  correctness, LSH recall, HE-vs-plaintext oracle, DP noise + budget, PPR/
  diffusion on toy graphs) plus httpx integration tests asserting I1–I4 and the
  seed→prune→reseed lifecycle. `uv run pytest` → all green.
- **Validation checklist** — `py_compile` → `ruff` → `mypy` after every change.

---

## 12. Dependency reality on Python 3.14

The project targets Python 3.14, which has sharp edges for the PET stack:

| Library                                              | Status on 3.14                | Consequence                                     |
| ---------------------------------------------------- | ----------------------------- | ----------------------------------------------- |
| **TenSEAL** (CKKS)                             | no wheel (cp39–cp313 only)   | HE auto-falls back to**Paillier**         |
| **diffprivlib**                                | broken (sklearn`_tree` ABI) | DP uses**OpenDP** (the project's primary) |
| **greenlet**                                   | needs explicit install        | required by SQLAlchemy async                    |
| networkx, numpy, faker, mmh3, aiosqlite, phe, opendp | fine                          | —                                              |

The design anticipated this: every heavy engine import is optional-guarded, and
the app boots on any machine via null/Paillier/OpenDP fallbacks. This is recorded
so a future reader doesn't "fix" a naive `pip install` that fails on TenSEAL.

---

## 13. Honest limitations

This is a **research prototype with a simulated coordinator**, not a deployed
MPC system. Being explicit about the gap is part of not doing "privacy theatre":

- **Simulated, not distributed, MPC.** PSI runs in one process; in reality each
  bank would run the blinding locally and only emit points. The ECDH adapter is
  an honest *simulation* of the protocol, not a multi-party deployment.
- **Honest-but-curious only.** No defense against a malicious coordinator that
  deviates from the protocol — that needs MP-SPDZ-style malicious security.
- **CKKS is approximate.** Risk thresholds are applied after decrypt with
  tolerance; the demo defaults to Paillier on 3.14 anyway.
- **ECDH resolution cost.** Modular exponentiation over a 2048-bit group makes a
  full re-resolve of thousands of records take tens of seconds; the UI uses the
  equivalent HMAC engine for snappy incremental adds.
- **Fuzzy linkage at the coordinator.** True privacy-preserving fuzzy matching is
  hard; here exact PSI carries the cross-bank load and LSH is demonstrated as an
  engine. Productionizing fuzzy PSI is future work (§6.1, [future.md](future.md)).

---

## 14. References

### Cryptography & PETs

- **PSI / DH-PSI** — [OpenMined/PSI](https://github.com/OpenMined/PSI) ·
  [IETF draft-wang-ppm-ecdh-psi](https://datatracker.ietf.org/doc/html/draft-wang-ppm-ecdh-psi-01) ·
  [RFC 3526 (MODP groups)](https://www.rfc-editor.org/rfc/rfc3526) ·
  Meadows (1986); Huberman, Franklin & Hogg (1999).
- **Record linkage** — Broder, *On the Resemblance and Containment of Documents*
  ([1997](https://doi.org/10.1109/SEQUEN.1997.666900)) · Indyk & Motwani, *LSH*
  ([STOC 1998](https://doi.org/10.1145/276698.276876)) · Leskovec, Rajaraman &
  Ullman, *[Mining of Massive Datasets](http://www.mmds.org/)* · private RL via
  LSH+PSI [arXiv:2203.14284](https://arxiv.org/pdf/2203.14284).
- **Union-find** — Tarjan ([JACM 1975](https://doi.org/10.1145/321879.321884)).
- **Homomorphic encryption** — Paillier ([EUROCRYPT 1999](https://doi.org/10.1007/3-540-48910-X_16)) ·
  CKKS, Cheon et al. ([ASIACRYPT 2017](https://doi.org/10.1007/978-3-319-70694-8_15)) ·
  [TenSEAL](https://github.com/OpenMined/TenSEAL) · [python-paillier](https://github.com/data61/python-paillier) ·
  [OpenFHE](https://www.openfhe.org/).
- **Differential privacy** — Dwork & Roth, *[Algorithmic Foundations of DP](https://www.cis.upenn.edu/~aaroth/Papers/privacybook.pdf)* (2014) ·
  Dwork et al., *Calibrating Noise* ([TCC 2006](https://doi.org/10.1007/11681878_14)) ·
  Bun & Steinke, *zCDP* ([arXiv:1605.02065](https://arxiv.org/abs/1605.02065)) ·
  [OpenDP](https://github.com/opendp/opendp) · [IBM diffprivlib](https://github.com/IBM/differential-privacy-library) ·
  [Tumult Analytics](https://arxiv.org/pdf/2212.04133).
- **HMAC** — [RFC 2104](https://www.rfc-editor.org/rfc/rfc2104) / [FIPS 198-1](https://csrc.nist.gov/pubs/fips/198-1/final).

### Graph & ML

- **PageRank** — Page, Brin, Motwani & Winograd ([1999](http://ilpubs.stanford.edu:8090/422/)) ·
  Haveliwala, *Topic-Sensitive PageRank* ([WWW 2002](https://doi.org/10.1145/511446.511513)).
- **GNNs for fraud** — survey [arXiv:2411.05815](https://arxiv.org/abs/2411.05815) ·
  GraphSAGE [Hamilton et al., 2017](https://arxiv.org/abs/1706.02216) ·
  GAT [Veličković et al., 2018](https://arxiv.org/abs/1710.10903).

### Real-world deployments, regulation & PETs landscape

- **COSMIC** (MAS Singapore) — [coverage](https://fintechnews.sg/93934/security/cosmic-platform-goes-live-in-singapore-to-combat-financial-crime/).
- **FATF** — [*Partnering in the Fight Against Financial Crime*](https://www.fatf-gafi.org/en/publications/Digitaltransformation/Partnering-in-the-fight-against-financial-crime.html) ·
  [*Private Sector Information Sharing* (2017)](https://www.fatf-gafi.org/en/publications/Fatfgeneral/Guidance-information-sharing.html) ·
  [40 Recommendations](https://www.fatf-gafi.org/en/the-fatf/fatf-recommendations.html).
- **Privacy technologies for financial intelligence** — survey [arXiv:2408.09935](https://arxiv.org/pdf/2408.09935).
- **Starlit** — privacy-preserving FL for financial fraud [arXiv:2401.10765](https://arxiv.org/pdf/2401.10765).
- **Collaborative AML with FHE graph ML** — [Springer chapter](https://link.springer.com/chapter/10.1007/978-3-031-80408-3_6).

### Stack

- [FastAPI](https://fastapi.tiangolo.com/) · [SQLAlchemy](https://docs.sqlalchemy.org/) ·
  [NetworkX](https://networkx.org/) · [Pydantic](https://docs.pydantic.dev/) ·
  [Faker](https://faker.readthedocs.io/) · [Cytoscape.js](https://js.cytoscape.org/)
  ([Bioinformatics 2016](https://doi.org/10.1093/bioinformatics/btv557)) ·
  [uv](https://docs.astral.sh/uv/) · [Ruff](https://docs.astral.sh/ruff/) · [mypy](https://mypy-lang.org/).

> See [`future.md`](future.md) for how every limitation above becomes a concrete
> production upgrade, and for the broader real-world scope.
