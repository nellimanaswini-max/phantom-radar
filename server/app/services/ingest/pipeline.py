"""End-to-end safe, idempotent ingest pipeline for raw retail files."""

from __future__ import annotations

import csv
import hashlib
import math
import shutil
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from app.domain.models import IngestRun, QuarantineRow, Sku, SourceKind, Store
from app.repositories.sqlite import (
    SQLAlchemyAuditRepository,
    SQLAlchemySystemMetadataRepository,
)
from app.security.audit import append_audit_event
from app.services.ingest.registry import (
    AdapterRegistry,
    SchemaMap,
    create_default_registry,
    load_schema_map,
)
from app.services.ingest.safety import UploadSafetyError, run_safe_parse_preflight

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
NUMERIC_FORMULA_PREFIXES = ("=", "+", "@", "\t", "\r")

CANONICAL_ARROW_SCHEMA = pa.schema(
    [
        ("date", pa.date32()),
        ("store_id", pa.string()),
        ("sku_id", pa.string()),
        ("units_sold", pa.float64()),
        ("on_hand", pa.float64()),
        ("on_promo", pa.bool_()),
        ("source", pa.string()),
        ("ingest_run_id", pa.string()),
    ]
)


class QualityGateError(ValueError):
    """Raised when quarantine rate or missing-day rate exceeds configured thresholds."""


@dataclass(frozen=True)
class IngestOutcome:
    """Result summary returned by `ingest_file`."""

    run_id: str
    status: str
    file_sha256: str
    raw_archive_path: Path | None
    parquet_path: Path | None
    report_path: Path | None
    rows_in: int
    rows_out: int
    rows_quarantined: int
    quarantine_rate: float
    missing_day_rate: float
    duplicate_count: int
    impossible_value_count: int
    formula_injection_count: int
    late_or_backdated_count: int
    message: str


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _read_header(path: Path, detected_format: str) -> list[str]:
    if detected_format == "parquet":
        return list(pq.ParquetFile(path).schema_arrow.names)
    delimiter = "\t" if detected_format == "tsv" else ","
    with path.open("r", encoding="utf-8", newline="") as handle:
        header = next(csv.reader(handle, delimiter=delimiter), None)
        return list(header) if header is not None else []


def _has_text_formula_prefix(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    stripped = value.lstrip(" ")
    return bool(stripped) and stripped.startswith(FORMULA_PREFIXES)


def _has_numeric_formula_prefix(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    stripped = value.lstrip(" ")
    return bool(stripped) and stripped.startswith(NUMERIC_FORMULA_PREFIXES)


def _parse_iso_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _parse_optional_float(value: Any, *, field_name: str) -> tuple[float | None, str | None]:
    if value is None:
        return None, None
    if isinstance(value, bool):
        return None, f"Invalid numeric type (bool) for '{field_name}'"
    if isinstance(value, (int, float)):
        fval = float(value)
        if not math.isfinite(fval):
            return None, f"Non-finite number in '{field_name}'"
        return fval, None
    if isinstance(value, str):
        text = value.strip()
        if text == "":
            return None, None
        if _has_numeric_formula_prefix(text):
            return None, f"Formula injection prefix in '{field_name}'"
        try:
            fval = float(text)
        except ValueError:
            return None, f"Invalid numeric value '{text}' in '{field_name}'"
        if not math.isfinite(fval):
            return None, f"Non-finite number in '{field_name}'"
        return fval, None
    return None, f"Unsupported value type for '{field_name}'"


def _parse_bool(value: Any, *, field_name: str) -> tuple[bool, str | None]:
    if value is None:
        return False, None
    if isinstance(value, bool):
        return value, None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value in (0, 1, 0.0, 1.0):
            return bool(int(value)), None
        return False, f"Invalid boolean numeric '{value}' in '{field_name}'"
    if isinstance(value, str):
        text = value.strip().lower()
        if text == "":
            return False, None
        if _has_text_formula_prefix(value):
            return False, f"Formula injection prefix in '{field_name}'"
        if text in {"1", "true", "yes", "y"}:
            return True, None
        if text in {"0", "false", "no", "n"}:
            return False, None
        return False, f"Invalid boolean value '{text}' in '{field_name}'"
    return False, f"Unsupported boolean type in '{field_name}'"


def _sanitize_raw_payload(record: dict[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for key, val in record.items():
        if isinstance(val, (date, datetime)):
            sanitized[str(key)] = val.isoformat()
        elif isinstance(val, (str, int, float, bool)) or val is None:
            sanitized[str(key)] = val
        else:
            sanitized[str(key)] = str(val)
    return sanitized


def _write_ingest_report(
    report_path: Path,
    *,
    run_id: str,
    source_filename: str,
    file_sha256: str,
    adapter_name: str,
    status: str,
    source_kind: SourceKind,
    rows_in: int,
    rows_out: int,
    rows_quarantined: int,
    quarantine_rate: float,
    missing_day_rate: float,
    gap_count: int,
    duplicate_count: int,
    impossible_value_count: int,
    formula_injection_count: int,
    late_or_backdated_count: int,
    quarantined: list[QuarantineRow],
) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# Ingest Quality Report - `{run_id}`",
        "",
        f"- **Status:** `{status}`",
        f"- **Source kind:** `{source_kind}`",
        f"- **Input file:** `{source_filename}`",
        f"- **File SHA-256:** `{file_sha256}`",
        f"- **Adapter:** `{adapter_name}`",
        "",
        "## Counts & Quality Metrics",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Rows in | {rows_in:,} |",
        f"| Rows out (canonical Parquet) | {rows_out:,} |",
        f"| Rows quarantined | {rows_quarantined:,} |",
        f"| Quarantine rate | {quarantine_rate:.2%} |",
        f"| Gap (missing store-SKU-day) count | {gap_count:,} |",
        f"| Missing-day rate | {missing_day_rate:.2%} |",
        f"| Duplicate keys quarantined | {duplicate_count:,} |",
        f"| Impossible values quarantined | {impossible_value_count:,} |",
        f"| Formula-injection cells quarantined | {formula_injection_count:,} |",
        f"| Late or back-dated rows | {late_or_backdated_count:,} |",
        "",
        "## Sample Quarantine Reasons",
        "",
    ]
    if not quarantined:
        lines.append("None (0 rows quarantined).")
    else:
        lines.append("| Row # | Reason |")
        lines.append("|---:|---|")
        for q in quarantined[:25]:
            lines.append(f"| {q.row_number} | {q.reason} |")
    lines.append("")
    report_path.write_text("\n".join(lines), encoding="utf-8")


def ingest_file(
    file_path: Path,
    *,
    metadata_repo: SQLAlchemySystemMetadataRepository,
    audit_repo: SQLAlchemyAuditRepository | None = None,
    raw_store_dir: Path,
    parquet_dir: Path,
    reports_dir: Path,
    source_kind: SourceKind = SourceKind.REAL,
    schema_map: SchemaMap | None = None,
    registry: AdapterRegistry | None = None,
    reference_date: date | None = None,
    admin_override: bool = False,
    override_actor_user_id: str | None = None,
    worker_delay_seconds: float = 0.0,
) -> IngestOutcome:
    """Safely validate, archive, quarantine, and ingest a raw retail file into Parquet."""
    active_schema = schema_map if schema_map is not None else load_schema_map()
    active_registry = registry if registry is not None else create_default_registry()
    now = datetime.now(UTC)
    ref_date = reference_date if reference_date is not None else now.date()

    detected_format = run_safe_parse_preflight(
        file_path,
        active_schema.limits,
        worker_delay_seconds=worker_delay_seconds,
    )
    file_sha256 = _sha256_file(file_path)

    raw_store_dir.mkdir(parents=True, exist_ok=True)
    archive_path = raw_store_dir / f"{file_sha256}{file_path.suffix.lower() or '.dat'}"
    if not archive_path.exists():
        shutil.copy2(file_path, archive_path)

    existing = metadata_repo.get_completed_ingest_by_sha256(file_sha256)
    if existing is not None:
        return IngestOutcome(
            run_id=existing.run_id,
            status="skipped_idempotent",
            file_sha256=file_sha256,
            raw_archive_path=archive_path,
            parquet_path=None,
            report_path=Path(existing.report_path),
            rows_in=existing.rows_in,
            rows_out=existing.rows_out,
            rows_quarantined=existing.rows_quarantined,
            quarantine_rate=0.0,
            missing_day_rate=0.0,
            duplicate_count=0,
            impossible_value_count=0,
            formula_injection_count=0,
            late_or_backdated_count=0,
            message=f"File already ingested cleanly in run '{existing.run_id}'; no changes made.",
        )

    header = _read_header(archive_path, detected_format)
    try:
        adapter = active_registry.resolve(detected_format, header, active_schema)
    except ValueError as exc:
        raise UploadSafetyError(str(exc)) from None

    run_id = f"ing_{now.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
    report_path = reports_dir / f"ingest_{run_id}.md"

    seen_keys: set[tuple[date, str, str]] = set()
    quarantined: list[QuarantineRow] = []

    out_dates: list[date] = []
    out_stores: list[str] = []
    out_skus: list[str] = []
    out_units_sold: list[float | None] = []
    out_on_hand: list[float | None] = []
    out_on_promo: list[bool] = []
    out_sources: list[str] = []
    out_run_ids: list[str] = []

    stores_seen: dict[str, Store] = {}
    skus_seen: dict[str, Sku] = {}
    observed_dates: list[date] = []
    distinct_pairs: set[tuple[str, str]] = set()

    rows_in = 0
    duplicate_count = 0
    impossible_count = 0
    formula_count = 0

    def _add_quarantine(row_num: int, reason: str, payload: dict[str, Any]) -> None:
        quarantined.append(
            QuarantineRow(
                quarantine_id=f"q_{uuid.uuid4().hex[:12]}",
                run_id=run_id,
                row_number=row_num,
                reason=reason,
                raw_payload=_sanitize_raw_payload(payload),
                source=source_kind,
                created_at=now,
            )
        )

    for row_num, rec in adapter.iter_rows(archive_path, detected_format, active_schema):
        rows_in += 1
        if rec.get("__malformed_row__"):
            _add_quarantine(row_num, "Malformed row: column count mismatch", rec)
            continue

        # Check all string fields for formula-injection prefixes first
        formula_col: str | None = None
        for col_name, val in rec.items():
            if col_name in {"units_sold", "on_hand", "unit_price", "unit_margin"}:
                if _has_numeric_formula_prefix(val):
                    formula_col = col_name
                    break
                if isinstance(val, str) and val.strip().startswith("-"):
                    # Negative numeric literal is allowed in units_sold (return), checked below;
                    # non-numeric starting with '-' like '-cmd' will fail numeric parsing or
                    # be caught as formula injection if non-numeric.
                    try:
                        float(val.strip())
                    except ValueError:
                        formula_col = col_name
                        break
            elif _has_text_formula_prefix(val):
                formula_col = col_name
                break

        if formula_col is not None:
            formula_count += 1
            _add_quarantine(
                row_num,
                f"Formula injection prefix detected in '{formula_col}'",
                rec,
            )
            continue

        obs_date = _parse_iso_date(rec.get("date"))
        if obs_date is None:
            _add_quarantine(row_num, "Invalid or missing ISO date", rec)
            continue
        if obs_date > ref_date:
            impossible_count += 1
            _add_quarantine(
                row_num,
                f"Future date '{obs_date.isoformat()}' exceeds reference '{ref_date.isoformat()}'",
                rec,
            )
            continue

        store_raw = rec.get("store_id")
        sku_raw = rec.get("sku_id")
        store_id = str(store_raw).strip() if store_raw is not None else ""
        sku_id = str(sku_raw).strip() if sku_raw is not None else ""
        if not store_id or not sku_id:
            _add_quarantine(row_num, "Missing required store_id or sku_id", rec)
            continue

        key = (obs_date, store_id, sku_id)
        if key in seen_keys:
            duplicate_count += 1
            _add_quarantine(
                row_num,
                f"Duplicate key ({obs_date.isoformat()}, {store_id}, {sku_id})",
                rec,
            )
            continue

        units_sold, sales_err = _parse_optional_float(
            rec.get("units_sold"), field_name="units_sold"
        )
        if sales_err is not None:
            _add_quarantine(row_num, sales_err, rec)
            continue

        on_hand, stock_err = _parse_optional_float(rec.get("on_hand"), field_name="on_hand")
        if stock_err is not None:
            _add_quarantine(row_num, stock_err, rec)
            continue
        if on_hand is not None and on_hand < 0:
            impossible_count += 1
            _add_quarantine(row_num, f"Impossible negative on_hand value ({on_hand})", rec)
            continue

        on_promo, promo_err = _parse_bool(rec.get("on_promo"), field_name="on_promo")
        if promo_err is not None:
            _add_quarantine(row_num, promo_err, rec)
            continue

        unit_price, price_err = _parse_optional_float(
            rec.get("unit_price"), field_name="unit_price"
        )
        if price_err is not None:
            _add_quarantine(row_num, price_err, rec)
            continue
        if unit_price is not None and unit_price < 0:
            impossible_count += 1
            _add_quarantine(row_num, f"Impossible negative unit_price ({unit_price})", rec)
            continue

        unit_margin, margin_err = _parse_optional_float(
            rec.get("unit_margin"), field_name="unit_margin"
        )
        if margin_err is not None:
            _add_quarantine(row_num, margin_err, rec)
            continue

        seen_keys.add(key)
        observed_dates.append(obs_date)
        distinct_pairs.add((store_id, sku_id))

        out_dates.append(obs_date)
        out_stores.append(store_id)
        out_skus.append(sku_id)
        out_units_sold.append(units_sold)
        out_on_hand.append(on_hand)
        out_on_promo.append(on_promo)
        out_sources.append(str(source_kind))
        out_run_ids.append(run_id)

        if store_id not in stores_seen:
            stores_seen[store_id] = Store(
                store_id=store_id,
                name=str(rec.get("store_name") or store_id),
                store_format=str(rec.get("store_format") or "standard"),
                region=str(rec.get("region") or "default"),
                timezone=str(rec.get("timezone") or "UTC"),
                source=source_kind,
                created_at=now,
            )
        if sku_id not in skus_seen:
            cat_raw = rec.get("category")
            skus_seen[sku_id] = Sku(
                sku_id=sku_id,
                name=str(rec.get("sku_name") or sku_id),
                category=str(cat_raw) if cat_raw not in (None, "") else None,
                unit_price=unit_price,
                unit_margin=unit_margin,
                source=source_kind,
                created_at=now,
            )

    rows_out = len(out_dates)
    rows_quarantined = len(quarantined)
    quarantine_rate = (rows_quarantined / rows_in) if rows_in > 0 else 0.0

    gap_count = 0
    missing_day_rate = 0.0
    late_count = 0
    if observed_dates and distinct_pairs:
        min_d = min(observed_dates)
        max_d = max(observed_dates)
        span_days = (max_d - min_d).days + 1
        expected_cells = span_days * len(distinct_pairs)
        gap_count = max(0, expected_cells - rows_out)
        missing_day_rate = gap_count / expected_cells if expected_cells > 0 else 0.0
        late_cutoff = max_d - timedelta(days=7)
        late_count = sum(1 for d in observed_dates if d < late_cutoff)

    gate_violations: list[str] = []
    if quarantine_rate > active_schema.quality_gates.max_quarantine_rate:
        gate_violations.append(
            f"quarantine rate {quarantine_rate:.2%} > limit "
            f"{active_schema.quality_gates.max_quarantine_rate:.2%}"
        )
    if missing_day_rate > active_schema.quality_gates.max_missing_day_rate:
        gate_violations.append(
            f"missing-day rate {missing_day_rate:.2%} > limit "
            f"{active_schema.quality_gates.max_missing_day_rate:.2%}"
        )

    if gate_violations and not admin_override:
        status = "rejected_quality_gate"
        _write_ingest_report(
            report_path,
            run_id=run_id,
            source_filename=file_path.name,
            file_sha256=file_sha256,
            adapter_name=adapter.name,
            status=status,
            source_kind=source_kind,
            rows_in=rows_in,
            rows_out=0,
            rows_quarantined=rows_quarantined,
            quarantine_rate=quarantine_rate,
            missing_day_rate=missing_day_rate,
            gap_count=gap_count,
            duplicate_count=duplicate_count,
            impossible_value_count=impossible_count,
            formula_injection_count=formula_count,
            late_or_backdated_count=late_count,
            quarantined=quarantined,
        )
        metadata_repo.record_ingest_run(
            IngestRun(
                run_id=run_id,
                adapter_name=adapter.name,
                file_sha256=file_sha256,
                rows_in=rows_in,
                rows_out=0,
                rows_quarantined=rows_quarantined,
                status=status,
                report_path=str(report_path),
                source=source_kind,
                started_at=now,
                finished_at=datetime.now(UTC),
            ),
            quarantined,
        )
        raise QualityGateError(
            f"Ingest run '{run_id}' refused by quality gate: {'; '.join(gate_violations)}."
        )

    status = "completed_override" if gate_violations and admin_override else "completed"
    if gate_violations and admin_override:
        if audit_repo is None or not override_actor_user_id:
            raise QualityGateError(
                "Admin quality-gate override requires an audit repository and actor user id."
            )
        details = {"run_id": run_id, "violations": gate_violations, "file_sha256": file_sha256}
        append_audit_event(
            audit_repo,
            actor_user_id=override_actor_user_id,
            action="ingest.quality_gate_override",
            target_type="ingest_run",
            target_id=run_id,
            details=details,
            source=source_kind,
            now=now,
        )

    parquet_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = parquet_dir / f"observations_{run_id}.parquet"
    table = pa.table(
        {
            "date": pa.array(out_dates, type=pa.date32()),
            "store_id": pa.array(out_stores, type=pa.string()),
            "sku_id": pa.array(out_skus, type=pa.string()),
            "units_sold": pa.array(out_units_sold, type=pa.float64()),
            "on_hand": pa.array(out_on_hand, type=pa.float64()),
            "on_promo": pa.array(out_on_promo, type=pa.bool_()),
            "source": pa.array(out_sources, type=pa.string()),
            "ingest_run_id": pa.array(out_run_ids, type=pa.string()),
        },
        schema=CANONICAL_ARROW_SCHEMA,
    )
    pq.write_table(table, parquet_path, compression="zstd")

    metadata_repo.upsert_stores_and_skus(list(stores_seen.values()), list(skus_seen.values()))
    _write_ingest_report(
        report_path,
        run_id=run_id,
        source_filename=file_path.name,
        file_sha256=file_sha256,
        adapter_name=adapter.name,
        status=status,
        source_kind=source_kind,
        rows_in=rows_in,
        rows_out=rows_out,
        rows_quarantined=rows_quarantined,
        quarantine_rate=quarantine_rate,
        missing_day_rate=missing_day_rate,
        gap_count=gap_count,
        duplicate_count=duplicate_count,
        impossible_value_count=impossible_count,
        formula_injection_count=formula_count,
        late_or_backdated_count=late_count,
        quarantined=quarantined,
    )
    metadata_repo.record_ingest_run(
        IngestRun(
            run_id=run_id,
            adapter_name=adapter.name,
            file_sha256=file_sha256,
            rows_in=rows_in,
            rows_out=rows_out,
            rows_quarantined=rows_quarantined,
            status=status,
            report_path=str(report_path),
            source=source_kind,
            started_at=now,
            finished_at=datetime.now(UTC),
        ),
        quarantined,
    )

    return IngestOutcome(
        run_id=run_id,
        status=status,
        file_sha256=file_sha256,
        raw_archive_path=archive_path,
        parquet_path=parquet_path,
        report_path=report_path,
        rows_in=rows_in,
        rows_out=rows_out,
        rows_quarantined=rows_quarantined,
        quarantine_rate=quarantine_rate,
        missing_day_rate=missing_day_rate,
        duplicate_count=duplicate_count,
        impossible_value_count=impossible_count,
        formula_injection_count=formula_count,
        late_or_backdated_count=late_count,
        message=(
            f"Ingested {rows_out} rows ({rows_quarantined} quarantined) to {parquet_path.name}."
        ),
    )


def _archive_sha256_file(src_path: Path, raw_store_dir: Path) -> tuple[str, Path]:
    raw_store_dir.mkdir(parents=True, exist_ok=True)
    digest = _sha256_file(src_path)
    archive_path = raw_store_dir / f"{digest}{src_path.suffix.lower() or '.dat'}"
    if not archive_path.exists():
        shutil.copy2(src_path, archive_path)
    return digest, archive_path


def _load_r1_store_master(path: Path, source_kind: SourceKind, now: datetime) -> list[Store]:
    stores: list[Store] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            sid = str(row.get("store_id", "")).strip()
            if not sid:
                continue
            opening_raw = str(row.get("opening_date", "")).strip()
            stores.append(
                Store(
                    store_id=sid,
                    name=str(row.get("store_name") or sid).strip(),
                    store_format=str(
                        row.get("format") or row.get("store_format") or "Market"
                    ).strip(),
                    region=str(row.get("region") or "default").strip(),
                    timezone="Asia/Kolkata",
                    source=source_kind,
                    created_at=now,
                    size_sqft=int(float(row["size_sqft"])) if row.get("size_sqft") else None,
                    city=str(row.get("city") or "").strip() or None,
                    state=str(row.get("state") or "").strip() or None,
                    city_tier=int(float(row["city_tier"])) if row.get("city_tier") else None,
                    opening_date=_parse_iso_date(opening_raw) if opening_raw else None,
                    label_split=str(row.get("label_split") or "").strip() or None,
                )
            )
    return stores


def _load_r1_sku_master(path: Path, source_kind: SourceKind, now: datetime) -> list[Sku]:
    skus: list[Sku] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            kid = str(row.get("sku_id", "")).strip()
            if not kid:
                continue
            price_raw = row.get("unit_price_inr") or row.get("unit_price")
            cost_raw = row.get("unit_cost_inr") or row.get("unit_cost")
            margin_raw = row.get("unit_margin_inr") or row.get("unit_margin")
            case_raw = row.get("case_pack")
            skus.append(
                Sku(
                    sku_id=kid,
                    name=str(row.get("sku_name") or kid).strip(),
                    category=str(row.get("category") or "").strip() or None,
                    unit_price=float(price_raw) if price_raw not in (None, "") else None,
                    unit_margin=float(margin_raw) if margin_raw not in (None, "") else None,
                    source=source_kind,
                    created_at=now,
                    sub_category=str(row.get("sub_category") or "").strip() or None,
                    brand=str(row.get("brand") or "").strip() or None,
                    pack_size=str(row.get("pack_size") or "").strip() or None,
                    unit_cost=float(cost_raw) if cost_raw not in (None, "") else None,
                    shelf_life_class=str(row.get("shelf_life_class") or "").strip() or None,
                    case_pack=int(float(case_raw)) if case_raw not in (None, "") else None,
                )
            )
    return skus


def ingest_r1_observations_vectorised(
    parquet_file: Path,
    *,
    metadata_repo: SQLAlchemySystemMetadataRepository,
    audit_repo: SQLAlchemyAuditRepository | None = None,
    raw_store_dir: Path,
    parquet_dir: Path,
    reports_dir: Path,
    source_kind: SourceKind = SourceKind.REAL,
    schema_map: SchemaMap | None = None,
    reference_date: date | None = None,
    admin_override: bool = False,
    override_actor_user_id: str | None = None,
    output_filename: str = "observations_real.parquet",
) -> IngestOutcome:
    """Vectorised DuckDB/PyArrow ingest for large R1 Parquet observations (~8M rows)."""
    import duckdb

    active_schema = schema_map if schema_map is not None else load_schema_map()
    now = datetime.now(UTC)
    ref_date = reference_date if reference_date is not None else now.date()

    detected_format = run_safe_parse_preflight(parquet_file, active_schema.limits)
    if detected_format != "parquet":
        raise UploadSafetyError(
            f"Vectorised observations ingest expects parquet, got {detected_format}"
        )

    file_sha256, archive_path = _archive_sha256_file(parquet_file, raw_store_dir)
    existing = metadata_repo.get_completed_ingest_by_sha256(file_sha256)
    if existing is not None:
        return IngestOutcome(
            run_id=existing.run_id,
            status="skipped_idempotent",
            file_sha256=file_sha256,
            raw_archive_path=archive_path,
            parquet_path=None,
            report_path=Path(existing.report_path),
            rows_in=existing.rows_in,
            rows_out=existing.rows_out,
            rows_quarantined=existing.rows_quarantined,
            quarantine_rate=0.0,
            missing_day_rate=0.0,
            duplicate_count=0,
            impossible_value_count=0,
            formula_injection_count=0,
            late_or_backdated_count=0,
            message=f"File already ingested cleanly in run '{existing.run_id}'; no changes made.",
        )

    pf = pq.ParquetFile(archive_path)
    header = list(pf.schema_arrow.names)
    c_date = active_schema.resolve_column("date", header)
    c_store = active_schema.resolve_column("store_id", header)
    c_sku = active_schema.resolve_column("sku_id", header)
    c_sales = active_schema.resolve_column("units_sold", header)
    c_stock = active_schema.resolve_column("on_hand", header)
    c_promo = active_schema.resolve_column("on_promo", header)
    if c_date is None or c_store is None or c_sku is None or c_sales is None or c_stock is None:
        raise UploadSafetyError(f"Parquet '{parquet_file.name}' missing required R1 columns.")

    def _qid(name: str) -> str:
        return '"' + name.replace('"', '""') + '"'

    promo_expr = f"CAST({_qid(c_promo)} AS BOOLEAN)" if c_promo is not None else "FALSE"
    run_id = f"ing_{now.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
    report_path = reports_dir / f"ingest_{run_id}.md"
    parquet_dir.mkdir(parents=True, exist_ok=True)
    out_parquet = parquet_dir / output_filename

    con = duckdb.connect(":memory:")
    try:
        con.read_parquet(str(archive_path)).create_view("raw_pq_input")
        con.execute(
            f"""
            CREATE OR REPLACE TEMP VIEW raw_obs AS
            SELECT
                ROW_NUMBER() OVER () AS rn,
                TRY_CAST({_qid(c_date)} AS DATE) AS d,
                TRIM(CAST({_qid(c_store)} AS VARCHAR)) AS sid,
                TRIM(CAST({_qid(c_sku)} AS VARCHAR)) AS kid,
                TRY_CAST({_qid(c_sales)} AS DOUBLE) AS sold,
                TRY_CAST({_qid(c_stock)} AS DOUBLE) AS stock,
                COALESCE({promo_expr}, FALSE) AS promo
            FROM raw_pq_input
            """  # noqa: S608
        )
        counts_rows = con.execute(
            """
            WITH keyed AS (
                SELECT *,
                    COUNT(*) OVER (PARTITION BY d, sid, kid) AS key_cnt,
                    CASE
                        WHEN d IS NULL THEN 'Invalid or missing date'
                        WHEN d > ? THEN 'Future date'
                        WHEN sid IS NULL OR sid = '' OR kid IS NULL OR kid = ''
                            THEN 'Missing key'
                        WHEN LEFT(sid, 1) IN ('=','+','-','@')
                            OR LEFT(kid, 1) IN ('=','+','-','@')
                            THEN 'Formula injection prefix'
                        WHEN stock IS NOT NULL AND stock < 0
                            THEN 'Impossible negative on_hand'
                        ELSE NULL
                    END AS bad_reason
                FROM raw_obs
            ),
            flagged AS (
                SELECT *,
                    CASE
                        WHEN bad_reason IS NOT NULL THEN bad_reason
                        WHEN key_cnt > 1
                            AND ROW_NUMBER() OVER (PARTITION BY d, sid, kid ORDER BY rn) > 1
                            THEN 'Duplicate key'
                        ELSE NULL
                    END AS q_reason
                FROM keyed
            )
            SELECT
                COUNT(*),
                COUNT(*) FILTER (WHERE q_reason IS NULL),
                COUNT(*) FILTER (WHERE q_reason IS NOT NULL),
                COUNT(*) FILTER (WHERE q_reason = 'Duplicate key'),
                COUNT(*) FILTER (WHERE q_reason IN ('Future date', 'Impossible negative on_hand')),
                COUNT(*) FILTER (WHERE q_reason = 'Formula injection prefix'),
                MIN(d) FILTER (WHERE q_reason IS NULL),
                MAX(d) FILTER (WHERE q_reason IS NULL),
                COUNT(DISTINCT (sid || '|' || kid)) FILTER (WHERE q_reason IS NULL)
            FROM flagged
            """,
            [ref_date],
        ).fetchall()
        if not counts_rows:
            raise UploadSafetyError(f"DuckDB returned no rows for '{parquet_file.name}'.")
        counts = counts_rows[0]
        rows_in, rows_out, rows_q, dup_cnt, imp_cnt, form_cnt, min_d, max_d, n_pairs = (
            int(counts[0]),
            int(counts[1]),
            int(counts[2]),
            int(counts[3]),
            int(counts[4]),
            int(counts[5]),
            counts[6],
            counts[7],
            int(counts[8]),
        )
        quarantine_rate = (rows_q / rows_in) if rows_in > 0 else 0.0
        gap_count = 0
        missing_day_rate = 0.0
        if min_d is not None and max_d is not None and n_pairs > 0:
            span_days = (max_d - min_d).days + 1
            expected_cells = span_days * n_pairs
            gap_count = max(0, expected_cells - rows_out)
            missing_day_rate = gap_count / expected_cells if expected_cells > 0 else 0.0

        quarantined: list[QuarantineRow] = []
        if rows_q > 0:
            bad_sample = con.execute(
                """
                WITH keyed AS (
                    SELECT *,
                        COUNT(*) OVER (PARTITION BY d, sid, kid) AS key_cnt,
                        CASE
                            WHEN d IS NULL THEN 'Invalid or missing date'
                            WHEN d > ? THEN 'Future date'
                            WHEN sid IS NULL OR sid = '' OR kid IS NULL OR kid = ''
                                THEN 'Missing key'
                            WHEN LEFT(sid, 1) IN ('=','+','-','@')
                                OR LEFT(kid, 1) IN ('=','+','-','@')
                                THEN 'Formula injection prefix'
                            WHEN stock IS NOT NULL AND stock < 0
                                THEN 'Impossible negative on_hand'
                            ELSE NULL
                        END AS bad_reason
                    FROM raw_obs
                ),
                flagged AS (
                    SELECT *,
                        CASE
                            WHEN bad_reason IS NOT NULL THEN bad_reason
                            WHEN key_cnt > 1
                                AND ROW_NUMBER() OVER (PARTITION BY d, sid, kid ORDER BY rn) > 1
                                THEN 'Duplicate key'
                            ELSE NULL
                        END AS q_reason
                    FROM keyed
                )
                SELECT rn, q_reason, CAST(d AS VARCHAR), sid, kid, sold, stock
                FROM flagged WHERE q_reason IS NOT NULL LIMIT 1000
                """,
                [ref_date],
            ).fetchall()
            for r_num, q_reason, d_str, sid, kid, sold, stock in bad_sample:
                quarantined.append(
                    QuarantineRow(
                        quarantine_id=f"q_{uuid.uuid4().hex[:12]}",
                        run_id=run_id,
                        row_number=int(r_num),
                        reason=str(q_reason),
                        raw_payload={
                            "date": d_str,
                            "store_id": sid,
                            "sku_id": kid,
                            "units_sold": sold,
                            "on_hand": stock,
                        },
                        source=source_kind,
                        created_at=now,
                    )
                )

        gate_violations: list[str] = []
        max_q = active_schema.quality_gates.max_quarantine_rate
        max_m = active_schema.quality_gates.max_missing_day_rate
        if quarantine_rate > max_q:
            gate_violations.append(f"quarantine rate {quarantine_rate:.2%} > limit {max_q:.2%}")
        if missing_day_rate > max_m:
            gate_violations.append(f"missing-day rate {missing_day_rate:.2%} > limit {max_m:.2%}")
        if gate_violations and not admin_override:
            status = "rejected_quality_gate"
            _write_ingest_report(
                report_path,
                run_id=run_id,
                source_filename=parquet_file.name,
                file_sha256=file_sha256,
                adapter_name="r1_vectorised_parquet_v1",
                status=status,
                source_kind=source_kind,
                rows_in=rows_in,
                rows_out=0,
                rows_quarantined=rows_q,
                quarantine_rate=quarantine_rate,
                missing_day_rate=missing_day_rate,
                gap_count=gap_count,
                duplicate_count=dup_cnt,
                impossible_value_count=imp_cnt,
                formula_injection_count=form_cnt,
                late_or_backdated_count=0,
                quarantined=quarantined,
            )
            raise QualityGateError(
                f"Ingest run '{run_id}' refused by quality gate: {'; '.join(gate_violations)}."
            )

        status = "completed_override" if gate_violations and admin_override else "completed"
        if gate_violations and admin_override:
            if audit_repo is None or not override_actor_user_id:
                raise QualityGateError(
                    "Admin quality-gate override requires an audit repository and actor user id."
                )
            details = {"run_id": run_id, "violations": gate_violations, "file_sha256": file_sha256}
            append_audit_event(
                audit_repo,
                actor_user_id=override_actor_user_id,
                action="ingest.quality_gate_override",
                target_type="ingest_run",
                target_id=run_id,
                details=details,
                source=source_kind,
                now=now,
            )

        # Write canonical Parquet via DuckDB Relation -> Arrow table (zero extra copy)
        arrow_tbl = con.sql(
            """
            WITH keyed AS (
                SELECT *,
                    COUNT(*) OVER (PARTITION BY d, sid, kid) AS key_cnt,
                    CASE
                        WHEN d IS NULL OR d > $1 THEN 1
                        WHEN sid IS NULL OR sid = '' OR kid IS NULL OR kid = '' THEN 1
                        WHEN LEFT(sid, 1) IN ('=','+','-','@')
                            OR LEFT(kid, 1) IN ('=','+','-','@') THEN 1
                        WHEN stock IS NOT NULL AND stock < 0 THEN 1
                        ELSE 0
                    END AS is_bad
                FROM raw_obs
            )
            SELECT
                d AS date,
                sid AS store_id,
                kid AS sku_id,
                sold AS units_sold,
                stock AS on_hand,
                promo AS on_promo,
                $2 AS source,
                $3 AS ingest_run_id
            FROM (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY d, sid, kid ORDER BY rn) AS k_rn
                FROM keyed
            )
            WHERE is_bad = 0 AND (key_cnt = 1 OR k_rn = 1)
            ORDER BY date, store_id, sku_id
            """,
            params=[ref_date, str(source_kind), run_id],
        ).to_arrow_table()
        pq.write_table(arrow_tbl.cast(CANONICAL_ARROW_SCHEMA), out_parquet, compression="zstd")
    finally:
        con.close()

    _write_ingest_report(
        report_path,
        run_id=run_id,
        source_filename=parquet_file.name,
        file_sha256=file_sha256,
        adapter_name="r1_vectorised_parquet_v1",
        status=status,
        source_kind=source_kind,
        rows_in=rows_in,
        rows_out=rows_out,
        rows_quarantined=rows_q,
        quarantine_rate=quarantine_rate,
        missing_day_rate=missing_day_rate,
        gap_count=gap_count,
        duplicate_count=dup_cnt,
        impossible_value_count=imp_cnt,
        formula_injection_count=form_cnt,
        late_or_backdated_count=0,
        quarantined=quarantined,
    )
    metadata_repo.record_ingest_run(
        IngestRun(
            run_id=run_id,
            adapter_name="r1_vectorised_parquet_v1",
            file_sha256=file_sha256,
            rows_in=rows_in,
            rows_out=rows_out,
            rows_quarantined=rows_q,
            status=status,
            report_path=str(report_path),
            source=source_kind,
            started_at=now,
            finished_at=datetime.now(UTC),
        ),
        quarantined,
    )
    return IngestOutcome(
        run_id=run_id,
        status=status,
        file_sha256=file_sha256,
        raw_archive_path=archive_path,
        parquet_path=out_parquet,
        report_path=report_path,
        rows_in=rows_in,
        rows_out=rows_out,
        rows_quarantined=rows_q,
        quarantine_rate=quarantine_rate,
        missing_day_rate=missing_day_rate,
        duplicate_count=dup_cnt,
        impossible_value_count=imp_cnt,
        formula_injection_count=form_cnt,
        late_or_backdated_count=0,
        message=(
            f"Vectorised ingest wrote {rows_out:,} rows ({rows_q:,} quarantined) "
            f"-> {out_parquet.name}."
        ),
    )


def ingest_r1_pack(
    data_dir: Path,
    *,
    metadata_repo: SQLAlchemySystemMetadataRepository,
    audit_repo: SQLAlchemyAuditRepository | None = None,
    raw_store_dir: Path,
    parquet_dir: Path,
    reports_dir: Path,
    source_kind: SourceKind = SourceKind.REAL,
    admin_override: bool = False,
    override_actor_user_id: str | None = None,
) -> dict[str, str]:
    """Ingest official R1 files by role (never ingesting samples or labels as observations)."""
    import duckdb

    now = datetime.now(UTC)
    summary: dict[str, str] = {}

    store_csv = data_dir / "store_master.csv"
    sku_csv = data_dir / "sku_master.csv"
    stores: list[Store] = []
    skus: list[Sku] = []
    if store_csv.is_file():
        _archive_sha256_file(store_csv, raw_store_dir)
        stores = _load_r1_store_master(store_csv, source_kind, now)
        summary["store_master.csv"] = f"loaded {len(stores)} stores into DB"
    if sku_csv.is_file():
        _archive_sha256_file(sku_csv, raw_store_dir)
        skus = _load_r1_sku_master(sku_csv, source_kind, now)
        summary["sku_master.csv"] = f"loaded {len(skus)} skus into DB"
    if stores or skus:
        metadata_repo.upsert_stores_and_skus(stores, skus)

    parquet_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(":memory:")
    try:
        for csv_name, out_name in (
            ("promotion_calendar.csv", "promotions_real.parquet"),
            ("holiday_calendar.csv", "holidays_real.parquet"),
        ):
            cal_path = data_dir / csv_name
            if cal_path.is_file():
                _archive_sha256_file(cal_path, raw_store_dir)
                cal_tbl = con.sql(
                    "SELECT *, $1 AS source FROM read_csv_auto($2, header=True)",
                    params=[str(source_kind), str(cal_path)],
                ).to_arrow_table()
                pq.write_table(cal_tbl, parquet_dir / out_name, compression="zstd")
                summary[csv_name] = f"archived and written -> {out_name}"
    finally:
        con.close()

    obs_pq = data_dir / "daily_sales_inventory.parquet"
    if obs_pq.is_file():
        outcome = ingest_r1_observations_vectorised(
            obs_pq,
            metadata_repo=metadata_repo,
            audit_repo=audit_repo,
            raw_store_dir=raw_store_dir,
            parquet_dir=parquet_dir,
            reports_dir=reports_dir,
            source_kind=source_kind,
            admin_override=admin_override,
            override_actor_user_id=override_actor_user_id,
        )
        summary["daily_sales_inventory.parquet"] = f"{outcome.status} - {outcome.message}"

    for skipped in (
        "daily_sales_inventory_sample_2stores.csv",
        "sample_submission.csv",
        "dev_labels.csv",
        "dev_truth.csv",
    ):
        if (data_dir / skipped).is_file() or (data_dir.parent / skipped).is_file():
            summary[skipped] = "skipped_by_role (never ingested as observations)"
    return summary
