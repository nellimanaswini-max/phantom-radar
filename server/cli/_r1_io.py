"""Shared R1 master/observation file loading helpers for CLI commands."""

from __future__ import annotations

import csv
from pathlib import Path

import duckdb
import numpy as np
from numpy.typing import NDArray


def load_master_metadata(
    data_dir: Path,
    *,
    use_sample: bool,
) -> tuple[dict[str, str], dict[str, str]]:
    """Load store formats and SKU categories from master CSVs."""
    store_formats: dict[str, str] = {}
    sku_categories: dict[str, str] = {}

    store_file = data_dir / ("stores_sample.csv" if use_sample else "store_master.csv")
    if store_file.is_file():
        with store_file.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                sid = str(row.get("store_id", "")).strip()
                fmt = str(row.get("format") or row.get("store_format") or "Market").strip()
                if sid:
                    store_formats[sid] = fmt

    sku_file = data_dir / ("skus_sample.csv" if use_sample else "sku_master.csv")
    if sku_file.is_file():
        with sku_file.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                kid = str(row.get("sku_id", "")).strip()
                cat = str(row.get("category") or "").strip()
                if kid and cat:
                    sku_categories[kid] = cat

    return store_formats, sku_categories


def load_sku_margins(data_dir: Path, *, use_sample: bool) -> dict[str, float]:
    """Load `unit_margin_inr` from `sku_master.csv` when available (used by business mode)."""
    margins: dict[str, float] = {}
    sku_file = data_dir / ("skus_sample.csv" if use_sample else "sku_master.csv")
    if sku_file.is_file():
        with sku_file.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                kid = str(row.get("sku_id", "")).strip()
                raw_m = row.get("unit_margin_inr")
                if kid and raw_m is not None and str(raw_m).strip() != "":
                    try:
                        margins[kid] = float(raw_m)
                    except ValueError:
                        continue
    return margins


def load_store_arrays(
    con: duckdb.DuckDBPyConnection,
    store_id: str,
    dates_d64: NDArray[np.datetime64],
    skus_arr: NDArray[np.str_],
    *,
    has_on_hand_eod: bool,
) -> tuple[
    NDArray[np.float64],
    NDArray[np.float64],
    NDArray[np.bool_],
    NDArray[np.bool_],
]:
    """Load dense causal arrays `(units_sold, on_hand, on_promo, recorded)` for one store."""
    n_skus = len(skus_arr)
    n_days = len(dates_d64)
    units_sold = np.full((n_skus, n_days), np.nan, dtype=np.float64)
    on_hand = np.full((n_skus, n_days), np.nan, dtype=np.float64)
    on_promo = np.zeros((n_skus, n_days), dtype=bool)
    recorded = np.zeros((n_skus, n_days), dtype=bool)

    query = (
        "SELECT CAST(date AS DATE) AS d, sku_id, CAST(units_sold AS DOUBLE) AS sold, "
        "CAST(on_hand_eod AS DOUBLE) AS stock, on_promo FROM obs_raw WHERE store_id = ?"
        if has_on_hand_eod
        else "SELECT CAST(date AS DATE) AS d, sku_id, CAST(units_sold AS DOUBLE) AS sold, "
        "CAST(on_hand AS DOUBLE) AS stock, on_promo FROM obs_raw WHERE store_id = ?"
    )
    arrs = con.execute(query, [store_id]).fetchnumpy()
    if len(arrs["d"]) == 0:
        return units_sold, on_hand, on_promo, recorded

    d_pos = np.searchsorted(dates_d64, arrs["d"].astype("datetime64[D]"))
    k_pos = np.searchsorted(skus_arr, arrs["sku_id"].astype(str))
    recorded[k_pos, d_pos] = True
    units_sold[k_pos, d_pos] = np.ma.filled(arrs["sold"].astype(np.float64), np.nan)
    on_hand[k_pos, d_pos] = np.ma.filled(arrs["stock"].astype(np.float64), np.nan)
    on_promo[k_pos, d_pos] = np.ma.filled(arrs["on_promo"].astype(bool), False)

    return units_sold, on_hand, on_promo, recorded
