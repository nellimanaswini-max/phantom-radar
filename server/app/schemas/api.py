"""Versioned /v1 request and allow-list response schemas."""

from __future__ import annotations

import datetime as dt
from typing import Any

from pydantic import Field

from app.domain.models import SourceKind, VerdictReasonCode
from app.schemas.common import ObjectiveChoice, StrictRequestModel, StrictResponseModel


class StoreSummarySchema(StrictResponseModel):
    """Explicit allow-list response schema for a store."""

    store_id: str
    name: str
    store_format: str
    region: str
    source: str


class StoresResponseSchema(StrictResponseModel):
    """Paginated list of stores accessible within caller scope."""

    stores: list[StoreSummarySchema]
    total: int
    limit: int
    offset: int


class DailyCandidateItemSchema(StrictResponseModel):
    """Explicit allow-list response schema for one ranked candidate row."""

    candidate_id: str
    rank: int
    sku_id: str
    confidence: float
    type: str
    is_hypothesis: bool
    reason: str
    evidence: dict[str, Any]
    onset_earliest: dt.date | None = None
    onset_most_likely: dt.date | None = None
    scope_flag: str = "store_local"
    source: str


class DailyListResponseSchema(StrictResponseModel):
    """Ranked daily list response (enforces at most 20 rows)."""

    store_id: str
    date: dt.date | None
    objective: ObjectiveChoice
    available_dates: list[dt.date]
    items: list[DailyCandidateItemSchema]


class SkuSummarySchema(StrictResponseModel):
    """Allow-list product SKU metadata attached to candidate details."""

    sku_id: str
    name: str
    category: str | None
    sub_category: str | None
    brand: str | None
    pack_size: str | None
    unit_price: float | None
    unit_margin: float | None
    shelf_life_class: str | None
    case_pack: int | None
    source: str


class CauseHypothesisSchema(StrictResponseModel):
    """Single cause hypothesis entry labelled explicitly as a hypothesis."""

    cause: str
    score: float | None = None
    evidence: str | None = None
    is_hypothesis: bool = True


class DetectabilitySummarySchema(StrictResponseModel):
    """Allow-list blind-spot and detectability summary for a store-SKU pair."""

    expected_daily_demand: float
    days_to_detect: int | None
    is_blind_spot: bool
    cycle_count_cadence_days: int | None
    source: str


class CandidateDetailResponseSchema(StrictResponseModel):
    """Full candidate detail with causal evidence, onset, cause hypotheses, and SKU info."""

    candidate_id: str
    candidate_date: dt.date
    store_id: str
    sku_id: str
    score: float
    candidate_type: str
    is_hypothesis: bool
    reason: str
    evidence: dict[str, Any]
    onset_earliest: dt.date | None
    onset_most_likely: dt.date | None
    cause_hypotheses: list[dict[str, Any]]
    scope_flag: str
    source: str
    sku: SkuSummarySchema | None
    detectability: DetectabilitySummarySchema | None


class SkuSeriesPointSchema(StrictResponseModel):
    """Single daily sales-vs-stock observation point for SKU time-series charts."""

    series_date: dt.date
    units_sold: float | None
    on_hand: float | None
    on_promo: bool
    suspicion_score: float | None
    source: str


class SkuSeriesResponseSchema(StrictResponseModel):
    """Paginated SKU time series (sales vs stock, promo flags, window)."""

    store_id: str
    sku_id: str
    window_days: int
    start_date: dt.date | None
    end_date: dt.date | None
    points: list[SkuSeriesPointSchema]
    total: int
    limit: int
    offset: int


class VerdictCreateRequestSchema(StrictRequestModel):
    """Store manager verification verdict payload (idempotency-key protected)."""

    sku_id: str = Field(min_length=1, max_length=64)
    verdict_date: dt.date
    reason_code: VerdictReasonCode
    idempotency_key: str = Field(min_length=4, max_length=128)
    previous_on_hand: float = Field(ge=0.0, le=1_000_000.0)
    new_on_hand: float | None = Field(default=None, ge=0.0, le=1_000_000.0)
    expected_daily_demand: float | None = Field(default=None, ge=0.0, le=100_000.0)
    lead_time_days: int | None = Field(default=None, ge=1, le=90)
    notes: str | None = Field(default=None, max_length=500)


class VerdictUndoRequestSchema(StrictRequestModel):
    """Optional confirmation body when undoing a recent phantom closure."""

    reason: str | None = Field(default=None, max_length=250)


class VerdictSummarySchema(StrictResponseModel):
    """Allow-list schema for an immutable verdict record."""

    verdict_id: str
    verdict_date: dt.date
    store_id: str
    sku_id: str
    user_id: str
    user_role: str
    reason_code: str
    idempotency_key: str
    notes: str | None
    source: str
    created_at: dt.datetime


class StockAdjustmentSchema(StrictResponseModel):
    """Allow-list schema for a stock adjustment linked to a confirmed phantom verdict."""

    adjustment_id: str
    verdict_id: str
    adjustment_date: dt.date
    store_id: str
    sku_id: str
    previous_on_hand: float
    new_on_hand: float
    is_reverted: bool
    source: str
    created_at: dt.datetime


class ReorderSuggestionSchema(StrictResponseModel):
    """Allow-list schema for a replenishment suggestion generated on phantom confirmation."""

    suggestion_id: str
    verdict_id: str
    suggestion_date: dt.date
    store_id: str
    sku_id: str
    expected_daily_demand: float
    lead_time_days: int
    suggested_qty: float
    assumption_note: str
    source: str
    created_at: dt.datetime


class VerdictCreateResponseSchema(StrictResponseModel):
    """Atomic verdict creation outcome (plus closure artifacts when phantom confirmed)."""

    idempotent_replay: bool
    verdict: VerdictSummarySchema
    stock_adjustment: StockAdjustmentSchema | None
    reorder_suggestion: ReorderSuggestionSchema | None
    state_reset_queued: bool


class VerdictsListResponseSchema(StrictResponseModel):
    """Paginated list of verdicts for a scoped store."""

    store_id: str
    verdicts: list[VerdictSummarySchema]
    total: int
    limit: int
    offset: int


class VerdictUndoResponseSchema(StrictResponseModel):
    """Outcome of reversing a recent phantom closure within the undo window."""

    verdict_id: str
    reverted_adjustment: StockAdjustmentSchema | None
    filter_state_restored: bool


class RecoverySummarySchema(StrictResponseModel):
    """Gated post-fix recovery summary."""

    confirmed_fix_count: int
    min_required_fixes: int
    is_gated: bool
    mean_recovery_ratio: float | None
    ci_low: float | None
    ci_high: float | None
    total_observed_units: float | None
    total_expected_units: float | None
    statement: str
    is_estimate: bool


class FixCardResponseSchema(StrictResponseModel):
    """Fix card combining verdict, stock adjustment, reorder suggestion, and recovery status."""

    verdict: VerdictSummarySchema
    stock_adjustment: StockAdjustmentSchema | None
    reorder_suggestion: ReorderSuggestionSchema | None
    recovery_summary: RecoverySummarySchema


class ReorderListResponseSchema(StrictResponseModel):
    """Paginated reorder suggestions for a scoped store."""

    store_id: str
    suggestions: list[ReorderSuggestionSchema]
    total: int
    limit: int
    offset: int


class ImpactRecalcRequestSchema(StrictRequestModel):
    """Assumption overrides for recalculating rupee-impact arithmetic."""

    checks_per_store_per_year: float | None = Field(default=None, ge=0.0, le=50_000.0)
    minutes_per_check: float | None = Field(default=None, ge=0.1, le=120.0)
    wage_per_hour_inr: float | None = Field(default=None, ge=0.0, le=10_000.0)
    substitution_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    recovery_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    store_similarity_scale: float | None = Field(default=None, ge=0.0, le=5.0)


class ImpactReportResponseSchema(StrictResponseModel):
    """Explicit allow-list rupee-impact report with DATA vs ASSUMPTION provenance."""

    dataset_name: str
    dataset_sha256: str
    formula: dict[str, str]
    tagged_inputs: list[dict[str, Any]]
    dev_stores_summary: dict[str, Any]
    chain_scaled_summary: dict[str, Any]
    dev_monte_carlo: dict[str, Any]
    chain_monte_carlo: dict[str, Any]
    sensitivity_table: list[dict[str, Any]]
    benchmark_comparison: list[dict[str, Any]]
    methodology_notes: list[str]
    source_report: str


class ModelLabResponseSchema(StrictResponseModel):
    """Model Lab validation, backtest, ablation, and calibration summary."""

    dataset_name: str
    source_kind: str
    commit: str | None
    obs_sha256: str | None
    truth_sha256: str | None
    generated_at_utc: str | None
    baselines: list[dict[str, Any]]
    ablations: list[dict[str, Any]]
    per_format: list[dict[str, Any]]
    per_store: list[dict[str, Any]]
    list_behaviour: dict[str, Any]
    learned_summary: dict[str, Any] | None
    calibration_table: list[dict[str, Any]]
    source_reports: list[str]


class SystemicIssueSchema(StrictResponseModel):
    """Allow-list schema for one HQ systemic issue."""

    issue_id: str
    issue_date: dt.date
    sku_id: str
    affected_store_ids: list[str]
    affected_store_count: int
    onset_date: dt.date | None
    estimated_lost_units: float
    summary: str
    source: str
    created_at: dt.datetime


class SystemicQueueResponseSchema(StrictResponseModel):
    """Paginated HQ systemic issue queue."""

    issues: list[SystemicIssueSchema]
    total: int
    limit: int
    offset: int


class BlindSpotItemSchema(StrictResponseModel):
    """Allow-list schema for one SKU-store detectability / blind-spot entry."""

    record_id: str
    store_id: str
    sku_id: str
    expected_daily_demand: float
    days_to_detect: int | None
    is_blind_spot: bool
    cycle_count_cadence_days: int | None
    source: str
    updated_at: dt.datetime


class BlindSpotMapResponseSchema(StrictResponseModel):
    """Paginated blind-spot map entries within caller scope."""

    items: list[BlindSpotItemSchema]
    blind_spot_count: int
    total: int
    limit: int
    offset: int


class StoreHealthItemSchema(StrictResponseModel):
    """Allow-list weekly store health estimate."""

    health_id: str
    week_start: dt.date
    store_id: str
    phantom_rate_estimate: float
    phantom_rate_ci_low: float
    phantom_rate_ci_high: float
    trend_delta: float
    cause_mix: dict[str, float]
    blind_spot_count: int
    is_estimate: bool = True
    source: str
    created_at: dt.datetime


class StoreHealthResponseSchema(StrictResponseModel):
    """Store health history and plain-English digest for one store."""

    store_id: str
    records: list[StoreHealthItemSchema]
    digest: str
    is_estimate: bool = True


class StoreHealthDigestResponseSchema(StrictResponseModel):
    """Scoped store health digest across authorized stores."""

    records: list[StoreHealthItemSchema]
    digest: str
    is_estimate: bool = True
    total: int
    limit: int
    offset: int


class AdminUserSchema(StrictResponseModel):
    """Allow-list admin view of user accounts (never includes password_hash)."""

    user_id: str
    username: str
    role: str
    is_active: bool
    store_ids: list[str]
    source: str
    created_at: dt.datetime


class AdminUsersResponseSchema(StrictResponseModel):
    """Paginated admin user list."""

    users: list[AdminUserSchema]
    total: int
    limit: int
    offset: int


class AdminUserStatusRequestSchema(StrictRequestModel):
    """Admin request to activate or deactivate a user account."""

    is_active: bool


class AdminInviteSummarySchema(StrictResponseModel):
    """Allow-list invite metadata (never exposes code_hash or raw invite code)."""

    invite_id: str
    role: str
    store_ids: list[str]
    expires_at: dt.datetime
    is_used: bool
    used_at: dt.datetime | None
    created_by: str
    source: str
    created_at: dt.datetime


class AdminInvitesResponseSchema(StrictResponseModel):
    """Paginated admin invite list."""

    invites: list[AdminInviteSummarySchema]
    total: int
    limit: int
    offset: int


class AdminAccessRequestItemSchema(StrictResponseModel):
    """Allow-list access request record for admin review queue."""

    request_id: str
    username: str
    note: str
    status: str
    assigned_role: str | None
    assigned_store_ids: list[str]
    reviewed_by: str | None
    reviewed_at: dt.datetime | None
    source: str
    created_at: dt.datetime


class AdminAccessRequestsResponseSchema(StrictResponseModel):
    """Paginated admin access-request review queue."""

    requests: list[AdminAccessRequestItemSchema]
    total: int
    limit: int
    offset: int


class AdminIngestRunSchema(StrictResponseModel):
    """Allow-list ingest run metadata."""

    run_id: str
    adapter_name: str
    file_sha256: str
    rows_in: int
    rows_out: int
    rows_quarantined: int
    status: str
    report_path: str
    source: str
    started_at: dt.datetime
    finished_at: dt.datetime | None


class AdminIngestRunsResponseSchema(StrictResponseModel):
    """Paginated admin ingest run list."""

    runs: list[AdminIngestRunSchema]
    total: int
    limit: int
    offset: int


class AdminUploadRequestSchema(StrictRequestModel):
    """Admin request to safely ingest an uploaded CSV, TSV, or Parquet payload."""

    filename: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=1, max_length=14_000_000)
    source: SourceKind = SourceKind.REAL
    admin_override: bool = False


class AdminUploadResponseSchema(StrictResponseModel):
    """Allow-list outcome of an admin-triggered safe file upload ingest."""

    run_id: str
    status: str
    file_sha256: str
    rows_in: int
    rows_out: int
    rows_quarantined: int
    quarantine_rate: float
    missing_day_rate: float
    message: str


class AdminQuarantineRowSchema(StrictResponseModel):
    """Allow-list quarantined input row summary."""

    quarantine_id: str
    run_id: str
    row_number: int
    reason: str
    raw_payload: dict[str, Any]
    source: str
    created_at: dt.datetime


class AdminQuarantineResponseSchema(StrictResponseModel):
    """Paginated quarantined rows for an ingest run."""

    run_id: str
    rows: list[AdminQuarantineRowSchema]
    total: int
    limit: int
    offset: int


class AdminConfigVersionSchema(StrictResponseModel):
    """Allow-list versioned configuration snapshot."""

    config_id: str
    version: int
    payload: dict[str, Any]
    created_by: str
    source: str
    created_at: dt.datetime


class AdminConfigVersionsResponseSchema(StrictResponseModel):
    """Paginated versioned configurations."""

    configs: list[AdminConfigVersionSchema]
    total: int
    limit: int
    offset: int


class AdminConfigCreateRequestSchema(StrictRequestModel):
    """Admin request to publish a new immutable config version."""

    payload: dict[str, str | int | float | bool] = Field(min_length=1, max_length=100)


class AdminAuditEntrySchema(StrictResponseModel):
    """Allow-list immutable hash-chained audit entry."""

    audit_id: str
    seq: int
    actor_user_id: str | None
    action: str
    target_type: str
    target_id: str
    details: dict[str, Any]
    prev_hash: str
    entry_hash: str
    source: str
    created_at: dt.datetime


class AdminAuditResponseSchema(StrictResponseModel):
    """Paginated audit log entries."""

    entries: list[AdminAuditEntrySchema]
    total: int
    limit: int
    offset: int


class AdminAuditVerifyResponseSchema(StrictResponseModel):
    """Hash-chain audit verification summary."""

    is_valid: bool
    entries_checked: int
    broken_seq: int | None
    reason: str | None


class AdminDataHealthResponseSchema(StrictResponseModel):
    """Summary of operational data health, row counts, and audit integrity."""

    stores_count: int
    skus_count: int
    candidates_count: int
    verdicts_count: int
    ingest_runs_count: int
    systemic_issues_count: int
    detectability_count: int
    chart_series_count: int
    audit_chain_valid: bool
    audit_entries_checked: int
    latest_ingest_run: AdminIngestRunSchema | None


class AdminDetectNowRequestSchema(StrictRequestModel):
    """Admin request to trigger detection refresh."""

    use_sample: bool = True


class AdminDetectNowResponseSchema(StrictResponseModel):
    """Outcome of running detection refresh."""

    source: str
    candidates_written: int
    message: str
