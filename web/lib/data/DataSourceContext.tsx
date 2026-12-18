"use client";

/**
 * In-memory runtime DataSource selector allowing instant one-click fallback to
 * bundled offline `demo` mode if `local` JSON fails to load. Uses React state
 * only — zero IndexedDB, localStorage, sessionStorage, or cookies.
 */
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useMemo,
  useState,
} from "react";
import { getDataSource } from "./index";
import type { DataSourceKind } from "./schemas";

interface DataSourceContextValue {
  readonly source: DataSourceKind;
  readonly configuredSource: DataSourceKind;
  readonly isDemoFallbackActive: boolean;
  readonly switchToDemo: () => void;
  readonly resetSource: () => void;
}

const initialSource = getDataSource();

const DataSourceContext = createContext<DataSourceContextValue>({
  source: initialSource,
  configuredSource: initialSource,
  isDemoFallbackActive: false,
  switchToDemo: () => {},
  resetSource: () => {},
});

export function DataSourceProvider({
  children,
  initialOverride,
}: {
  children: ReactNode;
  initialOverride?: DataSourceKind | null;
}) {
  const configuredSource = getDataSource();
  const [overrideSource, setOverrideSource] = useState<DataSourceKind | null>(
    initialOverride ?? null,
  );

  const switchToDemo = useCallback(() => {
    setOverrideSource("demo");
  }, []);

  const resetSource = useCallback(() => {
    setOverrideSource(null);
  }, []);

  const value = useMemo<DataSourceContextValue>(() => {
    const source = overrideSource ?? configuredSource;
    return {
      source,
      configuredSource,
      isDemoFallbackActive:
        overrideSource === "demo" && configuredSource !== "demo",
      switchToDemo,
      resetSource,
    };
  }, [configuredSource, overrideSource, resetSource, switchToDemo]);

  return (
    <DataSourceContext.Provider value={value}>
      {children}
    </DataSourceContext.Provider>
  );
}

export function useDataSource(): DataSourceContextValue {
  return useContext(DataSourceContext);
}
