import { describe, expect, it } from "vitest";
import { fixturesProvider } from "@/lib/data/fixtures";
import {
  buildDailyListCsv,
  CSV_ALLOWLIST_HEADERS,
  neutralizeCsvCell,
} from "@/lib/exportCsv";
import {
  appendVerdictRecord,
  computeDemoReorder,
  filterByConfidenceFloor,
  latestVerdictMap,
  type VerdictRecord,
} from "@/lib/verdicts";

describe("CSV export and formula-injection neutralization", () => {
  it("neutralizes cells starting with =, +, -, @, tab, or CR (even after spaces)", () => {
    expect(neutralizeCsvCell("=SUM(A1:A2)")).toBe("'=SUM(A1:A2)");
    expect(neutralizeCsvCell("+CMD()")).toBe("'+CMD()");
    expect(neutralizeCsvCell("-1+1")).toBe("'-1+1");
    expect(neutralizeCsvCell("@HYPERLINK()")).toBe("'@HYPERLINK()");
    expect(neutralizeCsvCell("  =1+1")).toBe("'  =1+1");
    expect(neutralizeCsvCell("\t=1")).toBe("'\t=1");
  });

  it("escapes quotes and commas while keeping clean allow-list headers", async () => {
    const list = await fixturesProvider.dailyList("FX-STR-01", "2026-09-30");
    const tampered = [
      {
        ...list.items[0],
        reason: '=HYPERLINK("http://evil.example","click"), check 6 units',
      },
    ];

    const csv = buildDailyListCsv(tampered);
    const lines = csv.trim().split("\r\n");
    expect(lines[0]).toBe(CSV_ALLOWLIST_HEADERS.join(","));
    expect(lines[1]).toContain(
      `"'=HYPERLINK(""http://evil.example"",""click""), check 6 units"`,
    );
  });
});

describe("In-memory append-only verdict log & Fix Card", () => {
  it("appends records immutably without mutating prior entries", () => {
    let log: readonly VerdictRecord[] = [];
    log = appendVerdictRecord(log, {
      storeId: "FX-STR-01",
      date: "2026-09-30",
      skuId: "FX-SKU-001",
      verdict: "not_phantom",
      previousOnHand: 12,
      expectedDailyRate: 2.0,
    });
    expect(log).toHaveLength(1);
    expect(log[0].adjustedOnHand).toBe(12);
    expect(log[0].reorder).toBeNull();

    const log2 = appendVerdictRecord(log, {
      storeId: "FX-STR-01",
      date: "2026-09-30",
      skuId: "FX-SKU-001",
      verdict: "found_phantom",
      previousOnHand: 12,
      expectedDailyRate: 2.5,
      leadTimeDays: 4,
    });
    expect(log).toHaveLength(1);
    expect(log2).toHaveLength(2);
    expect(log2[1].seq).toBe(2);
    expect(log2[1].adjustedOnHand).toBe(0);
    expect(log2[1].reorder?.suggestedQty).toBe(10);
    expect(log2[1].reorder?.assumptionLabel).toContain("ASSUMPTION");

    const map = latestVerdictMap(log2, "FX-STR-01", "2026-09-30");
    expect(map.get("FX-SKU-001")?.verdict).toBe("found_phantom");
  });

  it("computes reorder suggestion cleanly from rate and lead-time assumption", () => {
    const r = computeDemoReorder(1.4, 3);
    expect(r.suggestedQty).toBe(5);
    expect(r.leadTimeDays).toBe(3);
    expect(r.assumptionLabel).toContain("ASSUMPTION");
  });
});

describe("Empty-slot confidence floor filtering", () => {
  it("reports empty slots when fewer than 20 rows pass the floor", async () => {
    const list = await fixturesProvider.dailyList("FX-STR-01", "2026-09-30");
    const all = filterByConfidenceFloor(list.items, 0);
    expect(all.visibleItems).toHaveLength(20);
    expect(all.emptySlots).toBe(0);
    expect(all.emptySlotMessage).toBeNull();

    const filtered = filterByConfidenceFloor(list.items, 0.5);
    expect(filtered.visibleItems.length).toBeLessThan(20);
    expect(filtered.emptySlots).toBe(20 - filtered.visibleItems.length);
    expect(filtered.emptySlotMessage).toMatch(
      /Only \d+ items? met the confidence floor today/,
    );
  });
});
