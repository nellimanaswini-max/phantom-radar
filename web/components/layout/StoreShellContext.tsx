"use client";

import {
  createContext,
  type ReactNode,
  useContext,
  useMemo,
  useState,
} from "react";
import { useDataSource } from "@/lib/data/DataSourceContext";
import { useStores } from "@/lib/data/hooks";
import type { DataSourceKind, StoreSummary } from "@/lib/data/schemas";

export type DemoViewRole =
  "store_manager" | "regional_analyst" | "hq_planner" | "admin";

export const DEMO_VIEW_ROLES: ReadonlyArray<{
  value: DemoViewRole;
  label: string;
  note: string;
}> = [
  {
    value: "store_manager",
    label: "Store Manager",
    note: "Morning shelf-walk perspective (demo preview only — no auth or store lock).",
  },
  {
    value: "regional_analyst",
    label: "Regional Analyst",
    note: "Cross-store margin & precision perspective (demo preview only).",
  },
  {
    value: "hq_planner",
    label: "HQ Planner",
    note: "Chain-wide range & systemic perspective (demo preview only).",
  },
  {
    value: "admin",
    label: "Admin",
    note: "Operations & pipeline audit perspective (demo preview only).",
  },
];

interface StoreShellContextValue {
  source: DataSourceKind;
  stores: readonly StoreSummary[];
  storesLoading: boolean;
  storesError: string | null;
  selectedStoreId: string;
  setSelectedStoreId: (storeId: string) => void;
  selectedStore: StoreSummary | null;
  viewingAs: DemoViewRole;
  setViewingAs: (role: DemoViewRole) => void;
}

const StoreShellContext = createContext<StoreShellContextValue | null>(null);

export function StoreShellProvider({ children }: { children: ReactNode }) {
  const { source } = useDataSource();
  const { data, isLoading, error } = useStores();
  const stores = useMemo(() => data?.stores ?? [], [data]);
  const [chosenStoreId, setChosenStoreId] = useState<string>("");
  const [viewingAs, setViewingAs] = useState<DemoViewRole>("store_manager");

  const selectedStoreId = useMemo(() => {
    if (stores.length === 0) return "";
    if (chosenStoreId && stores.some((s) => s.store_id === chosenStoreId)) {
      return chosenStoreId;
    }
    return stores[0].store_id;
  }, [stores, chosenStoreId]);

  const selectedStore = useMemo(
    () => stores.find((s) => s.store_id === selectedStoreId) ?? null,
    [stores, selectedStoreId],
  );

  const value: StoreShellContextValue = {
    source: data?.source ?? source,
    stores,
    storesLoading: isLoading,
    storesError: error instanceof Error ? error.message : null,
    selectedStoreId,
    setSelectedStoreId: setChosenStoreId,
    selectedStore,
    viewingAs,
    setViewingAs,
  };

  return (
    <StoreShellContext.Provider value={value}>
      {children}
    </StoreShellContext.Provider>
  );
}

export function useStoreShell(): StoreShellContextValue {
  const ctx = useContext(StoreShellContext);
  if (!ctx) {
    throw new Error("useStoreShell must be used inside StoreShellProvider");
  }
  return ctx;
}
