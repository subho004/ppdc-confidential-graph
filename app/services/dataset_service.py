"""Dataset generation and seeding (plan §10).

Generation (writing files) is decoupled from seeding (loading files through the
real ingest pipeline). Seeding reads each bank's local ``customers.csv``,
HMAC-tokenizes the PII **in process**, and calls the same ingest path the API
uses — raw PII is consumed in memory and never written to any consortium table
(invariant I1).
"""

from __future__ import annotations

from app.core.config import settings
from app.core.exceptions import DatasetNotFoundError
from app.core.logging import get_logger
from app.schemas.consortium import (
    BankCreate,
    ContributionCreate,
    ContributionRecord,
    DatasetFileInfo,
    DatasetGenerateRequest,
    DatasetListResponse,
    DatasetSeedResponse,
    EntityResolveRequest,
    RelationshipIn,
)
from app.services.bank_service import BankService
from app.services.ingest_service import IngestService
from app.services.resolution_service import ResolutionService
from utils.csvio import count_rows, read_csv
from utils.hashing import hmac_token

logger = get_logger(__name__)

_DATASET_FILES = ("banks.csv", "customers.csv", "relationships.csv", "ground_truth.json")
_PII_FIELDS = ("pan", "aadhaar", "phone", "email", "address")


class DatasetService:
    """Generate seed files and load them through the ingest pipeline."""

    def __init__(
        self,
        bank_service: BankService,
        ingest_service: IngestService,
        resolution_service: ResolutionService,
    ) -> None:
        self._banks = bank_service
        self._ingest = ingest_service
        self._resolution = resolution_service

    def _dir(self):  # noqa: ANN202 - small private helper
        return settings.path(settings.datasets_dir)

    def generate(self, request: DatasetGenerateRequest) -> DatasetListResponse:
        from demo.synthetic_generator import generate_datasets

        generate_datasets(
            banks=request.banks,
            customers=request.customers,
            seed=request.seed,
            out_dir=self._dir(),
        )
        logger.info(
            "Generated datasets banks=%d customers=%d seed=%d",
            request.banks,
            request.customers,
            request.seed,
        )
        return self.list_files()

    def list_files(self) -> DatasetListResponse:
        base = self._dir()
        files = [
            DatasetFileInfo(name=name, rows=count_rows(base / name))
            for name in _DATASET_FILES
            if (base / name).exists()
        ]
        return DatasetListResponse(files=files)

    async def seed(self) -> DatasetSeedResponse:
        base = self._dir()
        if not (base / "banks.csv").exists() or not (base / "customers.csv").exists():
            raise DatasetNotFoundError()

        bank_rows = read_csv(base / "banks.csv")
        customers = read_csv(base / "customers.csv")
        relationships = read_csv(base / "relationships.csv")

        # Register banks and map code -> id.
        code_to_id: dict[str, str] = {}
        for row in bank_rows:
            bank = await self._banks.register(
                BankCreate(name=row["name"], code=row["bank_code"])
            )
            code_to_id[row["bank_code"]] = bank.id

        # Index relationships by their source local ref (bank-scoped at ingest).
        rel_index: dict[str, list[dict[str, str]]] = {}
        for r in relationships:
            rel_index.setdefault(r["src_local_ref"], []).append(r)

        # Group customers by bank.
        by_bank: dict[str, list[dict[str, str]]] = {}
        for cust in customers:
            by_bank.setdefault(cust["bank_code"], []).append(cust)

        records_loaded = 0
        for code, rows in by_bank.items():
            bank_id = code_to_id.get(code)
            if bank_id is None:
                continue
            # One batch per bank so intra-bank relationship endpoints resolve.
            records = [self._to_record(row, rel_index) for row in rows]
            await self._ingest.ingest(
                bank_id, ContributionCreate(source="seed", records=records)
            )
            records_loaded += len(records)

        resolution = await self._resolution.resolve(EntityResolveRequest())
        edges_loaded = sum(len(v) for v in rel_index.values())
        logger.info(
            "Seed complete banks=%d records=%d entities=%d",
            len(code_to_id),
            records_loaded,
            resolution.entities_total,
        )
        return DatasetSeedResponse(
            banks_loaded=len(code_to_id),
            records_loaded=records_loaded,
            entities_total=resolution.entities_total,
            edges_loaded=edges_loaded,
        )

    @staticmethod
    def _to_record(
        row: dict[str, str], rel_index: dict[str, list[dict[str, str]]]
    ) -> ContributionRecord:
        """Tokenize one raw customer row locally into a PII-free record."""

        ref = row["local_ref"]
        field_tokens = {
            field: hmac_token(field, row[field])
            for field in _PII_FIELDS
            if row.get(field)
        }
        relationships = [
            RelationshipIn(
                dst_ref_token=hmac_token("ref", rel["dst_local_ref"]),
                edge_type=rel.get("edge_type", "shares"),
                strength=float(rel.get("strength", 1.0)),
            )
            for rel in rel_index.get(ref, [])
        ]
        return ContributionRecord(
            ref_token=hmac_token("ref", ref),
            field_tokens=field_tokens,
            relationships=relationships,
        )


__all__ = ["DatasetService"]
