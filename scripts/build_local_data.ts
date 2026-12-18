/**
 * Builds static local-mode JSON files into `web/public/local-data/` (git-ignored)
 * from `submission/R1_predictions.csv`, `reports/impact.json`, `server/config/schema_map.yaml`,
 * and optional `data/raw/` observations.
 *
 * Usage (from `web/`): `pnpm build:local-data`
 */
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  type CauseHypothesis,
  type DailyListItem,
  ImpactResponseSchema,
  type PredictedType,
  type StoreFormat,
  StoresResponseSchema,
  type StoreSummary,
  sortDailyItemsStably,
} from "../web/lib/data/schemas.ts";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..");
const OUT_DIR = path.join(REPO_ROOT, "web", "public", "local-data");

interface SchemaAliases {
  [canonicalField: string]: string[];
}

function parseSchemaMapAliases(yamlPath: string): SchemaAliases {
  const lines = fs.readFileSync(yamlPath, "utf8").split(/\r?\n/);
  const aliases: SchemaAliases = {};
  let inAliases = false;
  let currentKey: string | null = null;

  for (const line of lines) {
    if (/^column_aliases:\s*$/.test(line)) {
      inAliases = true;
      continue;
    }
    if (inAliases && /^\S/.test(line)) {
      break;
    }
    if (!inAliases) continue;

    const keyMatch = /^  ([a-zA-Z0-9_]+):\s*$/.exec(line);
    if (keyMatch) {
      currentKey = keyMatch[1];
      aliases[currentKey] = [];
      continue;
    }
    const itemMatch = /^    -\s+([a-zA-Z0-9_]+)\s*$/.exec(line);
    if (itemMatch && currentKey) {
      aliases[currentKey].push(itemMatch[1]);
    }
  }
  return aliases;
}

function parseCsvRows(text: string): Record<string, string>[] {
  const rows: string[][] = [];
  let currentRow: string[] = [];
  let currentField = "";
  let inQuotes = false;

  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          currentField += '"';
          i += 1;
        } else {
          inQuotes = false;
        }
      } else {
        currentField += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ",") {
      currentRow.push(currentField);
      currentField = "";
    } else if (ch === "\n") {
      currentRow.push(currentField);
      if (currentRow.some((cell) => cell.length > 0)) {
        rows.push(currentRow);
      }
      currentRow = [];
      currentField = "";
    } else if (ch !== "\r") {
      currentField += ch;
    }
  }

  if (currentField.length > 0 || currentRow.length > 0) {
    currentRow.push(currentField);
    if (currentRow.some((cell) => cell.length > 0)) {
      rows.push(currentRow);
    }
  }

  if (rows.length < 2) return [];
  const header = rows[0].map((h) => h.trim());
  const records: Record<string, string>[] = [];

  for (let r = 1; r < rows.length; r += 1) {
    const row = rows[r];
    const obj: Record<string, string> = {};
    for (let c = 0; c < header.length; c += 1) {
      obj[header[c]] = row[c] ?? "";
    }
    records.push(obj);
  }
  return records;
}

function resolveCol(
  row: Record<string, string>,
  aliases: SchemaAliases,
  canonical: string,
): string | undefined {
  const candidates = aliases[canonical] ?? [canonical];
  for (const name of candidates) {
    if (name in row && row[name] !== "") {
      return row[name];
    }
  }
  return undefined;
}

function normalizeStoreFormat(raw: string | undefined): StoreFormat {
  if (raw === "Hyper" || raw === "Market" || raw === "Express") {
    return raw;
  }
  return "Market";
}

function normalizePredictedType(raw: string): PredictedType {
  if (raw === "phantom" || raw === "misplaced" || raw === "delisted" || raw === "") {
    return raw;
  }
  return "";
}

function findRawDataDir(): string | null {
  const candidates = [
    process.env.RAW_DATA_DIR,
    path.join(REPO_ROOT, "data", "raw", "data"),
    path.join(REPO_ROOT, "data", "raw"),
  ].filter((p): p is string => Boolean(p));

  for (const dir of candidates) {
    const parquetPath = path.join(dir, "daily_sales_inventory.parquet");
    const storeMasterPath = path.join(dir, "store_master.csv");
    if (fs.existsSync(parquetPath) || fs.existsSync(storeMasterPath)) {
      return dir;
    }
  }
  return null;
}

function parseReasonFields(
  reason: string,
  predictedType: PredictedType,
): {
  silentDays: number | null;
  onHand: number | null;
  expectedRate: number | null;
  lostUnits: number | null;
  causeHypothesis: CauseHypothesis | null;
} {
  const silentMatch = /(\d+)d(?:\s+silent|\s+with|,)/i.exec(reason);
  const stockMatch = /(\d+(?:\.\d+)?)\s+(?:frozen\s+)?on\s+hand/i.exec(reason);
  const rateMatch = /~(\d+(?:\.\d+)?)\/d/i.exec(reason);
  const lostMatch = /~(\d+(?:\.\d+)?)\s+lost/i.exec(reason);

  const causeHypothesis: CauseHypothesis | null =
    predictedType === "misplaced" && /hypothesis/i.test(reason)
      ? {
          cause: "transposition_or_misshelf",
          label: "Misplaced / sibling SKU uplift (hypothesis)",
          evidence: reason,
          is_hypothesis: true,
        }
      : null;

  return {
    silentDays: silentMatch ? Number.parseInt(silentMatch[1], 10) : null,
    onHand: stockMatch ? Number.parseFloat(stockMatch[1]) : null,
    expectedRate: rateMatch ? Number.parseFloat(rateMatch[1]) : null,
    lostUnits: lostMatch ? Number.parseFloat(lostMatch[1]) : null,
    causeHypothesis,
  };
}

function tryExtractRawSeries(
  rawDir: string,
  aliases: SchemaAliases,
  flaggedPairs: Set<string>,
  seriesOutDir: string,
): boolean {
  const parquetPath = path.join(rawDir, "daily_sales_inventory.parquet");
  if (!fs.existsSync(parquetPath)) {
    return false;
  }

  const pyWin = path.join(REPO_ROOT, "server", ".venv", "Scripts", "python.exe");
  const pyUnix = path.join(REPO_ROOT, "server", ".venv", "bin", "python");
  const pythonBin = fs.existsSync(pyWin)
    ? pyWin
    : fs.existsSync(pyUnix)
      ? pyUnix
      : null;

  if (!pythonBin) {
    return false;
  }

  const pairsFile = path.join(OUT_DIR, "_pairs.tmp.json");
  fs.writeFileSync(pairsFile, JSON.stringify([...flaggedPairs]), "utf8");

  const pyScript = `
import json, pathlib, duckdb
pairs = set(json.loads(pathlib.Path(${JSON.stringify(pairsFile)}).read_text()))
con = duckdb.connect()
cols = {r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('${parquetPath.replace(/\\/g, "/")}')").fetchall()}
date_col = next(c for c in ${JSON.stringify(aliases.date ?? ["date"])} if c in cols)
store_col = next(c for c in ${JSON.stringify(aliases.store_id ?? ["store_id"])} if c in cols)
sku_col = next(c for c in ${JSON.stringify(aliases.sku_id ?? ["sku_id"])} if c in cols)
sales_col = next(c for c in ${JSON.stringify(aliases.units_sold ?? ["units_sold"])} if c in cols)
stock_col = next(c for c in ${JSON.stringify(aliases.on_hand ?? ["on_hand_eod", "on_hand"])} if c in cols)
promo_col = next(c for c in ${JSON.stringify(aliases.on_promo ?? ["on_promo"])} if c in cols)
rows = con.execute(f"""
  SELECT CAST({date_col} AS VARCHAR) AS d, {store_col} AS st, {sku_col} AS sk,
         {sales_col} AS sold, {stock_col} AS oh, {promo_col} AS pr
  FROM read_parquet('${parquetPath.replace(/\\/g, "/")}')
  WHERE CAST({date_col} AS DATE) >= DATE '2026-08-01'
  ORDER BY d ASC
""").fetchall()
grouped = {}
for d, st, sk, sold, oh, pr in rows:
    key = f"{st}__{sk}"
    if key in pairs:
        grouped.setdefault(key, []).append({
            "date": d[:10],
            "units_sold": None if sold is None else float(sold),
            "expected_units": None,
            "on_hand": None if oh is None else float(oh),
            "on_promo": bool(pr),
        })
out_dir = pathlib.Path(${JSON.stringify(seriesOutDir)})
out_dir.mkdir(parents=True, exist_ok=True)
for key, pts in grouped.items():
    st, sk = key.split("__", 1)
    (out_dir / f"{key}.json").write_text(json.dumps({
        "store_id": st,
        "sku_id": sk,
        "window_days": len(pts[-28:]),
        "points": pts[-28:],
        "onset_window": None,
        "silent_days": None,
        "series_source": "local_raw",
        "fallback_notice": None,
    }))
`;

  try {
    execFileSync(pythonBin, ["-c", pyScript], { stdio: "pipe" });
    return true;
  } catch {
    return false;
  } finally {
    if (fs.existsSync(pairsFile)) {
      fs.unlinkSync(pairsFile);
    }
  }
}

function main(): void {
  const csvPath = path.join(REPO_ROOT, "submission", "R1_predictions.csv");
  if (!fs.existsSync(csvPath)) {
    throw new Error(`Missing submission CSV: ${csvPath}`);
  }

  const schemaMapPath = path.join(REPO_ROOT, "server", "config", "schema_map.yaml");
  const aliases = parseSchemaMapAliases(schemaMapPath);
  const predictionRows = parseCsvRows(fs.readFileSync(csvPath, "utf8"));
  if (predictionRows.length === 0) {
    throw new Error("submission/R1_predictions.csv contains zero data rows.");
  }

  const rawDir = findRawDataDir();
  const storeMetaMap = new Map<string, Partial<StoreSummary>>();
  const skuMetaMap = new Map<string, { sku_name: string | null; category: string | null }>();

  if (rawDir) {
    const storeMasterPath = path.join(rawDir, "store_master.csv");
    if (fs.existsSync(storeMasterPath)) {
      for (const row of parseCsvRows(fs.readFileSync(storeMasterPath, "utf8"))) {
        const sid = resolveCol(row, aliases, "store_id");
        if (!sid) continue;
        const tierStr = resolveCol(row, aliases, "city_tier");
        const splitRaw = resolveCol(row, aliases, "label_split");
        storeMetaMap.set(sid, {
          store_name: resolveCol(row, aliases, "store_name") ?? `Store ${sid}`,
          store_format: normalizeStoreFormat(resolveCol(row, aliases, "store_format")),
          region: resolveCol(row, aliases, "region") ?? "India",
          city_tier: tierStr ? Number.parseInt(tierStr, 10) : null,
          label_split:
            splitRaw === "dev_labelled" || splitRaw === "test_hidden"
              ? splitRaw
              : "synthetic",
        });
      }
    }

    const skuMasterPath = path.join(rawDir, "sku_master.csv");
    if (fs.existsSync(skuMasterPath)) {
      for (const row of parseCsvRows(fs.readFileSync(skuMasterPath, "utf8"))) {
        const skuId = resolveCol(row, aliases, "sku_id");
        if (!skuId) continue;
        skuMetaMap.set(skuId, {
          sku_name: resolveCol(row, aliases, "sku_name") ?? null,
          category: resolveCol(row, aliases, "category") ?? null,
        });
      }
    }
  }

  // Group predictions by store -> date
  const byStore = new Map<string, Map<string, DailyListItem[]>>();
  const flaggedPairs = new Set<string>();

  for (const row of predictionRows) {
    const date = row.date?.trim();
    const storeId = row.store_id?.trim();
    const skuId = row.sku_id?.trim();
    const rank = Number.parseInt(row.rank ?? "", 10);
    const confidence = Number.parseFloat(row.confidence ?? "");
    const reason = (row.reason ?? "").trim() || "No evidence reason provided";
    const predictedType = normalizePredictedType((row.predicted_type ?? "").trim());

    if (!date || !storeId || !skuId || Number.isNaN(rank) || Number.isNaN(confidence)) {
      continue;
    }
    flaggedPairs.add(`${storeId}__${skuId}`);
    const skuMeta = skuMetaMap.get(skuId);
    const parsedFields = parseReasonFields(reason, predictedType);
    const item: DailyListItem = {
      candidate_id: `${date}::${storeId}::${skuId}`,
      date,
      store_id: storeId,
      sku_id: skuId,
      rank: Math.max(1, Math.min(20, rank)),
      confidence: Math.max(0, Math.min(1, confidence)),
      reason,
      predicted_type: predictedType,
      is_hypothesis: predictedType === "misplaced",
      sku_name: skuMeta?.sku_name ?? null,
      category: skuMeta?.category ?? null,
      silent_days: parsedFields.silentDays,
      on_hand: parsedFields.onHand,
      expected_daily_rate: parsedFields.expectedRate,
      estimated_lost_units: parsedFields.lostUnits,
      onset_earliest: null,
      onset_most_likely: null,
      onset_latest: null,
      cause_hypothesis: parsedFields.causeHypothesis,
      source: "local",
    };

    if (!byStore.has(storeId)) byStore.set(storeId, new Map());
    const storeDates = byStore.get(storeId)!;
    if (!storeDates.has(date)) storeDates.set(date, []);
    storeDates.get(date)!.push(item);
  }

  fs.rmSync(OUT_DIR, { recursive: true, force: true });
  fs.mkdirSync(path.join(OUT_DIR, "daily"), { recursive: true });

  const formats: StoreFormat[] = ["Hyper", "Market", "Express"];
  const regions = ["South", "West", "North", "East"];
  const storesList: StoreSummary[] = [];

  const sortedStoreIds = [...byStore.keys()].sort();
  sortedStoreIds.forEach((storeId, idx) => {
    const dateMap = byStore.get(storeId)!;
    const sortedDates = [...dateMap.keys()].sort();
    const byDateObj: Record<string, DailyListItem[]> = {};
    for (const d of sortedDates) {
      byDateObj[d] = sortDailyItemsStably(dateMap.get(d)!);
    }

    fs.writeFileSync(
      path.join(OUT_DIR, "daily", `${encodeURIComponent(storeId)}.json`),
      JSON.stringify({
        store_id: storeId,
        available_dates: sortedDates,
        by_date: byDateObj,
      }),
      "utf8",
    );

    const meta = storeMetaMap.get(storeId);
    storesList.push({
      store_id: storeId,
      store_name: meta?.store_name ?? `Saffron ${formats[idx % formats.length]} ${storeId}`,
      store_format: meta?.store_format ?? formats[idx % formats.length],
      region: meta?.region ?? regions[idx % regions.length],
      city_tier: meta?.city_tier ?? null,
      label_split: meta?.label_split ?? "test_hidden",
      available_dates: sortedDates,
    });
  });

  const storesPayload = StoresResponseSchema.parse({
    source: "local",
    stores: storesList,
  });
  fs.writeFileSync(path.join(OUT_DIR, "stores.json"), JSON.stringify(storesPayload), "utf8");

  // Impact JSON from reports/impact.json
  const impactSrcPath = path.join(REPO_ROOT, "reports", "impact.json");
  const impactRaw = JSON.parse(fs.readFileSync(impactSrcPath, "utf8")) as {
    dataset_name: string;
    dataset_sha256: string;
    tagged_inputs: Array<{
      name: string;
      label: string;
      value: number;
      unit: string;
      tag: "DATA" | "ASSUMPTION";
      source: string;
    }>;
    dev_stores_summary: {
      scope_label: string;
      n_stores: number;
      uses_store_similarity_assumption: boolean;
      episodes_caught: number;
      recovered_margin_inr: number;
      verification_cost_inr: number;
      net_recovered_inr: number;
      roi_multiple: number;
    };
    chain_scaled_summary: {
      scope_label: string;
      n_stores: number;
      uses_store_similarity_assumption: boolean;
      episodes_caught: number;
      recovered_margin_inr: number;
      verification_cost_inr: number;
      net_recovered_inr: number;
      roi_multiple: number;
    };
    methodology_notes: string[];
  };

  const impactPayload = ImpactResponseSchema.parse({
    dataset_name: impactRaw.dataset_name,
    dataset_sha256: impactRaw.dataset_sha256,
    source: "local",
    is_synthetic: true,
    tagged_inputs: impactRaw.tagged_inputs.map((inp) => ({
      name: inp.name,
      label: inp.label,
      value: inp.value,
      unit: inp.unit,
      tag: inp.tag,
      source: inp.source,
    })),
    dev_stores_summary: {
      scope_label: impactRaw.dev_stores_summary.scope_label,
      n_stores: impactRaw.dev_stores_summary.n_stores,
      uses_store_similarity_assumption:
        impactRaw.dev_stores_summary.uses_store_similarity_assumption,
      episodes_caught: impactRaw.dev_stores_summary.episodes_caught,
      recovered_margin_inr: impactRaw.dev_stores_summary.recovered_margin_inr,
      verification_cost_inr: impactRaw.dev_stores_summary.verification_cost_inr,
      net_recovered_inr: impactRaw.dev_stores_summary.net_recovered_inr,
      roi_multiple: impactRaw.dev_stores_summary.roi_multiple,
    },
    chain_scaled_summary: {
      scope_label: impactRaw.chain_scaled_summary.scope_label,
      n_stores: impactRaw.chain_scaled_summary.n_stores,
      uses_store_similarity_assumption:
        impactRaw.chain_scaled_summary.uses_store_similarity_assumption,
      episodes_caught: impactRaw.chain_scaled_summary.episodes_caught,
      recovered_margin_inr: impactRaw.chain_scaled_summary.recovered_margin_inr,
      verification_cost_inr: impactRaw.chain_scaled_summary.verification_cost_inr,
      net_recovered_inr: impactRaw.chain_scaled_summary.net_recovered_inr,
      roi_multiple: impactRaw.chain_scaled_summary.roi_multiple,
    },
    methodology_notes: impactRaw.methodology_notes,
  });
  fs.writeFileSync(path.join(OUT_DIR, "impact.json"), JSON.stringify(impactPayload), "utf8");

  const hasRawSeries = rawDir
    ? tryExtractRawSeries(rawDir, aliases, flaggedPairs, path.join(OUT_DIR, "series"))
    : false;

  const catalogueSkus = [...skuMetaMap.entries()]
    .slice(0, 800)
    .map(([sku_id, meta]) => ({
      sku_id,
      sku_name: meta.sku_name,
      category: meta.category,
    }));

  fs.writeFileSync(
    path.join(OUT_DIR, "catalogue.json"),
    JSON.stringify({
      has_catalogue: catalogueSkus.length > 0,
      skus: catalogueSkus,
    }),
    "utf8",
  );

  fs.writeFileSync(
    path.join(OUT_DIR, "manifest.json"),
    JSON.stringify({
      source: "local",
      has_raw_series: hasRawSeries,
      has_catalogue: catalogueSkus.length > 0,
      generated_at_utc: new Date().toISOString(),
      store_count: storesList.length,
      row_count: predictionRows.length,
    }),
    "utf8",
  );

  console.log(
    `Built local-data: ${storesList.length} stores, ${predictionRows.length} rows, has_raw_series=${hasRawSeries}`,
  );
}

main();
