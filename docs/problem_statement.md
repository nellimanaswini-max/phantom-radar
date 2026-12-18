# R1: The Phantom Stock-Out Detector

Problem Statement ID: R1 (Saffron Retail Group — TalentAP Mega Hackathon 2026)
Use Case: The Phantom Stock-Out Detector

## Problem Context

A store's system says 6 units are in stock, so the item never gets reordered and never shows as out-of-stock online, but the units are actually lost, misplaced, or stolen. The shelf is empty, sales quietly go to zero, and nobody notices for weeks. This is one of retail's most expensive invisible leaks.

## Problem Objective

Given daily sales and system inventory, flag SKU-store combinations where the recorded stock is almost certainly wrong, and rank them so a store manager can physically verify only the top 20 each morning.

## Resources & Data Provided

- 548 days (`2025-04-01` to `2026-09-30`) of daily sales and end-of-day system inventory (`on_hand_eod`) across 25 stores (`Hyper`, `Market`, `Express`), 800 SKUs, and 14,544 stocked SKU-store pairs
- Store master (`size_sqft`, `format`, `city_tier`, `region`, `label_split`), SKU master (`category`, `sub_category`, `brand`, `unit_price_inr`, `unit_cost_inr`, `unit_margin_inr`, `case_pack`), promotion calendar, and holiday calendar
- Public dev labels (`dev_labels.csv` / `dev_truth.csv`) on 13 `dev_labelled` stores (`2026-06-04`..`2026-09-02`) and hidden labels on 12 `test_hidden` stores (`2026-09-03`..`2026-09-30`), scored by `evaluate.py` (`phantom` and `misplaced` positive; `delisted` decoy)

## Assumptions & Constraints

- Sales of exactly zero for N consecutive days while stock is positive is suspicious, they choose N and justify it
- Demand is roughly stable week-over-week unless a promotion or holiday is flagged
- Slow-moving SKUs legitimately have zero-sales days; the model must not drown in these false positives
- No store-level camera, RFID, or staff data exists
- A manager can verify at most 20 SKUs per store per day, the model must respect this budget

## Expected Outcome

1. A ranked daily "go check this shelf" list: store, SKU, confidence, and a one-line reason in plain English
2. `evaluate.py` score = `precision@20` per store-day (the metric that actually matters to a manager), plus `recall` on the hidden labels
3. A simple screen or notebook view showing the sales-vs-stock chart for any flagged SKU so the manager trusts the alert
4. An estimate of annual rupees recovered, with the arithmetic shown

## Stretch Goal

Distinguish "phantom stock-out" from "misplaced on wrong shelf" from "delisted item" using different signal shapes.
