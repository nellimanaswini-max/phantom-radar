"use client";

import { useQuery } from "@tanstack/react-query";
import { useDataSource } from "./DataSourceContext";
import { getDataProvider } from "./index";

export const dataQueryKeys = {
  stores: (source: string) => ["stores", source] as const,
  dailyList: (source: string, storeId: string, date?: string) =>
    ["daily-list", source, storeId, date ?? "latest"] as const,
  candidate: (source: string, id: string) => ["candidate", source, id] as const,
  skuSeries: (source: string, storeId: string, skuId: string, window: number) =>
    ["sku-series", source, storeId, skuId, window] as const,
  storeShelf: (source: string, storeId: string) =>
    ["store-shelf", source, storeId] as const,
  impact: (source: string) => ["impact", source] as const,
};

export function useStores() {
  const { source } = useDataSource();
  const provider = getDataProvider(source);
  return useQuery({
    queryKey: dataQueryKeys.stores(source),
    queryFn: () => provider.listStores(),
    staleTime: 60_000,
    retry: source === "local" ? false : 1,
  });
}

export function useDailyList(storeId: string | undefined, date?: string) {
  const { source } = useDataSource();
  const provider = getDataProvider(source);
  return useQuery({
    queryKey: dataQueryKeys.dailyList(source, storeId ?? "", date),
    queryFn: () => {
      if (!storeId) {
        throw new Error("No store selected");
      }
      return provider.dailyList(storeId, date);
    },
    enabled: Boolean(storeId),
    staleTime: 30_000,
    retry: source === "local" ? false : 1,
  });
}

export function useCandidate(id: string | undefined) {
  const { source } = useDataSource();
  const provider = getDataProvider(source);
  return useQuery({
    queryKey: dataQueryKeys.candidate(source, id ?? ""),
    queryFn: () => {
      if (!id) {
        throw new Error("No candidate selected");
      }
      return provider.candidate(id);
    },
    enabled: Boolean(id),
    retry: source === "local" ? false : 1,
  });
}

export function useSkuSeries(
  storeId: string | undefined,
  skuId: string | undefined,
  window = 28,
) {
  const { source } = useDataSource();
  const provider = getDataProvider(source);
  return useQuery({
    queryKey: dataQueryKeys.skuSeries(
      source,
      storeId ?? "",
      skuId ?? "",
      window,
    ),
    queryFn: () => {
      if (!storeId || !skuId) {
        throw new Error("Store and SKU are required");
      }
      return provider.skuSeries(storeId, skuId, window);
    },
    enabled: Boolean(storeId && skuId),
    retry: source === "local" ? false : 1,
  });
}

export function useStoreShelf(storeId: string | undefined) {
  const { source } = useDataSource();
  const provider = getDataProvider(source);
  return useQuery({
    queryKey: dataQueryKeys.storeShelf(source, storeId ?? ""),
    queryFn: () => {
      if (!storeId) {
        throw new Error("No store selected");
      }
      return provider.storeShelf(storeId);
    },
    enabled: Boolean(storeId),
    staleTime: 60_000,
    retry: false,
  });
}

export function useImpact() {
  const { source } = useDataSource();
  const provider = getDataProvider(source);
  return useQuery({
    queryKey: dataQueryKeys.impact(source),
    queryFn: () => provider.impact(),
    staleTime: 60_000,
    retry: source === "local" ? false : 1,
  });
}
