/**
 * DataProvider selector driven by `NEXT_PUBLIC_DATA_SOURCE=fixtures|local` (default `fixtures`).
 */
import { fixturesProvider } from "./fixtures";
import { localProvider } from "./local";
import type { DataProvider } from "./provider";
import { type DataSourceKind, DataSourceKindSchema } from "./schemas";

export function getDataSource(override?: string): DataSourceKind {
  const raw = override ?? process.env.NEXT_PUBLIC_DATA_SOURCE ?? "fixtures";
  const parsed = DataSourceKindSchema.safeParse(raw);
  return parsed.success ? parsed.data : "fixtures";
}

export function getDataProvider(override?: DataSourceKind): DataProvider {
  const kind = override ?? getDataSource();
  return kind === "local" ? localProvider : fixturesProvider;
}
