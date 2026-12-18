"""Local evaluator matching `data/raw/evaluate.py` rules (fixed K=20 over full truth grid).

Used for synthetic CI evaluation and mirrored verification tests against official `evaluate.py`.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

K = 20
POSITIVE_TYPES = frozenset({"phantom", "misplaced"})
DECOY_TYPES = frozenset({"delisted"})
VALID_TYPES = POSITIVE_TYPES | DECOY_TYPES


@dataclass(frozen=True)
class EvaluationResult:
    """Summary metrics aligned with `data/raw/evaluate.py`."""

    precision_at_k: float
    recall: float
    episode_recall: float
    ceiling_precision_at_k: float
    share_of_flags_on_delisted: float
    type_accuracy: float | None
    k: int
    store_days_evaluated: int
    store_days_missing: int
    true_positives: int
    total_predicted: int
    total_ground_truth_positives: int
    total_positive_episodes: int
    source_label: str = "synthetic"


@dataclass(frozen=True)
class SubmissionEvalRow:
    """Normalised submission row passed to local scorer."""

    obs_date: date
    store_id: str
    sku_id: str
    rank: int
    confidence: float
    reason: str
    predicted_type: str = ""


@dataclass(frozen=True)
class TruthEvalRow:
    """Normalised truth row aligned with `dev_truth.csv` schema."""

    obs_date: date
    store_id: str
    sku_id: str
    label_type: str
    episode_id: str


def evaluate_predictions(
    *,
    predictions_by_store_day: Mapping[tuple[date, str], list[str]],
    positives_by_store_day: Mapping[tuple[date, str], set[str]],
    truth_rows: Iterable[TruthEvalRow] | None = None,
    predicted_types: Mapping[tuple[date, str, str], str] | None = None,
    k: int = K,
    source_label: str = "synthetic",
) -> EvaluationResult:
    """Compute official R1 precision@20 (hits / 20 fixed denominator) and recall metrics.

    Every `(date, store_id)` formed by the Cartesian product `dates x stores` in truth
    is scored with fixed denominator `k` (20): empty or short lists do NOT shrink `k`.
    """
    for (day, store_id), preds in predictions_by_store_day.items():
        if len(preds) > k:
            raise ValueError(
                f"Budget violation on ({day.isoformat()}, {store_id}): {len(preds)} > {k}"
            )

    if truth_rows is not None:
        truth_list = list(truth_rows)
        all_dates = sorted({r.obs_date for r in truth_list})
        all_stores = sorted({r.store_id for r in truth_list})
        scope = [(d, s) for d in all_dates for s in all_stores]
        truth_lookup: dict[tuple[date, str, str], TruthEvalRow] = {
            (r.obs_date, r.store_id, r.sku_id): r for r in truth_list
        }
        pos_by_sd: dict[tuple[date, str], int] = defaultdict(int)
        pos_episodes: set[str] = set()
        total_truth_pos = 0
        for r in truth_list:
            if r.label_type in POSITIVE_TYPES:
                pos_by_sd[(r.obs_date, r.store_id)] += 1
                pos_episodes.add(r.episode_id)
                total_truth_pos += 1
    else:
        all_dates = sorted({d for d, _ in positives_by_store_day})
        all_stores = sorted({s for _, s in positives_by_store_day})
        scope = [(d, s) for d in all_dates for s in all_stores]
        truth_lookup = {}
        pos_by_sd = {key: len(vals) for key, vals in positives_by_store_day.items()}
        pos_episodes = set()
        total_truth_pos = sum(len(v) for v in positives_by_store_day.values())

    if not scope:
        total_pred = sum(len(v[:k]) for v in predictions_by_store_day.values())
        return EvaluationResult(
            precision_at_k=0.0,
            recall=0.0,
            episode_recall=0.0,
            ceiling_precision_at_k=0.0,
            share_of_flags_on_delisted=0.0,
            type_accuracy=None,
            k=k,
            store_days_evaluated=0,
            store_days_missing=0,
            true_positives=0,
            total_predicted=total_pred,
            total_ground_truth_positives=0,
            total_positive_episodes=0,
            source_label=source_label,
        )

    scope_set = set(scope)
    p_sum = 0.0
    ceiling_sum = 0.0
    total_tp = 0
    total_scored_rows = 0
    total_delisted_hits = 0
    missing_store_days = 0
    caught_episodes: set[str] = set()
    typed_correct = 0
    typed_total = 0

    for key in scope:
        preds = list(dict.fromkeys(predictions_by_store_day.get(key, [])))[:k]
        if not preds:
            missing_store_days += 1
        total_scored_rows += len(preds)

        hits = 0
        if truth_rows is not None:
            for sku_id in preds:
                tr = truth_lookup.get((key[0], key[1], sku_id))
                if tr is not None:
                    if tr.label_type in POSITIVE_TYPES:
                        hits += 1
                        caught_episodes.add(tr.episode_id)
                    elif tr.label_type in DECOY_TYPES:
                        total_delisted_hits += 1
                    if predicted_types is not None and tr.label_type in VALID_TYPES:
                        p_type = predicted_types.get((key[0], key[1], sku_id), "").strip().lower()
                        if p_type != "":
                            typed_total += 1
                            if p_type == tr.label_type:
                                typed_correct += 1
        else:
            truth_skus = positives_by_store_day.get(key, set())
            hits = len(set(preds) & truth_skus)

        p_sum += hits / float(k)
        total_tp += hits
        n_pos_here = pos_by_sd.get(key, 0)
        ceiling_sum += min(n_pos_here, k) / float(k)

    total_pred = sum(len(v[:k]) for key, v in predictions_by_store_day.items() if key in scope_set)
    return EvaluationResult(
        precision_at_k=p_sum / len(scope),
        recall=(total_tp / total_truth_pos) if total_truth_pos > 0 else 0.0,
        episode_recall=(len(caught_episodes) / len(pos_episodes)) if pos_episodes else 0.0,
        ceiling_precision_at_k=ceiling_sum / len(scope),
        share_of_flags_on_delisted=(
            total_delisted_hits / total_scored_rows if total_scored_rows > 0 else 0.0
        ),
        type_accuracy=(typed_correct / typed_total) if typed_total > 0 else None,
        k=k,
        store_days_evaluated=len(scope),
        store_days_missing=missing_store_days,
        true_positives=total_tp,
        total_predicted=total_pred,
        total_ground_truth_positives=total_truth_pos,
        total_positive_episodes=len(pos_episodes),
        source_label=source_label,
    )


def evaluate_csv_files(
    *,
    submission_path_str: str,
    truth_path_str: str,
    source_label: str = "real",
) -> EvaluationResult:
    """Load official submission & truth CSVs and compute exact `evaluate.py`-parity scores."""
    preds_by_sd: dict[tuple[date, str], list[str]] = defaultdict(list)
    pred_types: dict[tuple[date, str, str], str] = {}
    with open(submission_path_str, encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            norm = {k.strip().lower(): v for k, v in row.items()}
            d = date.fromisoformat(norm["date"].strip())
            sid = norm["store_id"].strip()
            kid = norm["sku_id"].strip()
            preds_by_sd[(d, sid)].append(kid)
            ptype = norm.get("predicted_type", "").strip().lower()
            pred_types[(d, sid, kid)] = ptype

    truth_rows: list[TruthEvalRow] = []
    pos_map: dict[tuple[date, str], set[str]] = defaultdict(set)
    with open(truth_path_str, encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            d = date.fromisoformat(row["date"].strip())
            sid = row["store_id"].strip()
            kid = row["sku_id"].strip()
            ltype = row["label_type"].strip().lower()
            ep_id = row["episode_id"].strip()
            truth_rows.append(
                TruthEvalRow(
                    obs_date=d,
                    store_id=sid,
                    sku_id=kid,
                    label_type=ltype,
                    episode_id=ep_id,
                )
            )
            if ltype in POSITIVE_TYPES:
                pos_map[(d, sid)].add(kid)

    return evaluate_predictions(
        predictions_by_store_day=preds_by_sd,
        positives_by_store_day=pos_map,
        truth_rows=truth_rows,
        predicted_types=pred_types,
        k=K,
        source_label=source_label,
    )


def build_prediction_map(rows: list[tuple[date, str, str]]) -> dict[tuple[date, str], list[str]]:
    """Group `(date, store_id, sku_id)` tuples into ordered store-day SKU lists."""
    grouped: dict[tuple[date, str], list[str]] = defaultdict(list)
    for obs_date, store_id, sku_id in rows:
        grouped[(obs_date, store_id)].append(sku_id)
    return dict(grouped)
