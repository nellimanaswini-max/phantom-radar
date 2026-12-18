/**
 * Browser-side allow-list CSV export with spreadsheet formula injection guard.
 *
 * Mirrors `RULES.md` §D26: cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r`
 * (including after leading whitespace) are prefixed with a single quote `'`.
 */
import type { DailyListItem } from "@/lib/data/schemas";

const FORMULA_TRIGGER_RE = /^[\s]*[=+\-@\t\r]/;

export const CSV_ALLOWLIST_HEADERS = [
  "date",
  "store_id",
  "sku_id",
  "rank",
  "confidence",
  "predicted_type",
  "reason",
  "on_hand",
  "onset_most_likely",
  "estimated_lost_units",
  "cause_hypothesis",
] as const;

export function neutralizeCsvCell(raw: unknown): string {
  if (raw === null || raw === undefined) {
    return "";
  }
  const str = String(raw);
  const safe = FORMULA_TRIGGER_RE.test(str) ? `'${str}` : str;
  if (/[",\r\n]/.test(safe)) {
    return `"${safe.replace(/"/g, '""')}"`;
  }
  return safe;
}

export function buildDailyListCsv(items: readonly DailyListItem[]): string {
  const lines: string[] = [CSV_ALLOWLIST_HEADERS.join(",")];

  for (const item of items) {
    const row = [
      item.date,
      item.store_id,
      item.sku_id,
      item.rank,
      item.confidence.toFixed(4),
      item.predicted_type,
      item.reason,
      item.on_hand ?? "",
      item.onset_most_likely ?? "",
      item.estimated_lost_units ?? "",
      item.cause_hypothesis
        ? `${item.cause_hypothesis.label} (hypothesis)`
        : "",
    ];
    lines.push(row.map((cell) => neutralizeCsvCell(cell)).join(","));
  }

  return `${lines.join("\r\n")}\r\n`;
}

export function downloadCsvFile(filename: string, csvContent: string): void {
  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.style.display = "none";
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
