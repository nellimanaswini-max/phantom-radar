/**
 * Swappable DataProvider contract for Phantom Radar frontend.
 *
 * Implementations:
 *  - `FixturesDataProvider` (`NEXT_PUBLIC_DATA_SOURCE=fixtures`, default)
 *  - `LocalDataProvider` (`NEXT_PUBLIC_DATA_SOURCE=local`, built from R1 CSV)
 *  - `DemoDataProvider` (`NEXT_PUBLIC_DATA_SOURCE=demo`, bundled offline synthetic snapshot)
 *  - Future `ApiDataProvider` (OpenAPI client)
 */
import type {
  CandidateDetail,
  DailyListResponse,
  DataSourceKind,
  ImpactResponse,
  SkuSeriesResponse,
  StoreShelfResponse,
  StoresResponse,
} from "./schemas";

export interface DataProvider {
  readonly source: DataSourceKind;
  listStores(): Promise<StoresResponse>;
  dailyList(storeId: string, date?: string): Promise<DailyListResponse>;
  candidate(id: string): Promise<CandidateDetail>;
  skuSeries(
    storeId: string,
    skuId: string,
    window?: number,
  ): Promise<SkuSeriesResponse>;
  storeShelf(storeId: string): Promise<StoreShelfResponse>;
  impact(): Promise<ImpactResponse>;
}
