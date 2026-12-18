"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, Suspense } from "react";
import {
  DEMO_VIEW_ROLES,
  type DemoViewRole,
  useStoreShell,
} from "@/components/layout/StoreShellContext";
import { StickerBadge } from "@/components/retail/StickerBadge";
import { TapeStrip } from "@/components/retail/TapeStrip";
import { DataFallbackNotice } from "@/components/ui/DataFallbackNotice";
import { ErrorBoundary } from "@/components/ui/ErrorBoundary";
import { Icon, type IconName } from "@/components/ui/Icon";
import { Select, type SelectOption } from "@/components/ui/Select";
import { useDataSource } from "@/lib/data/DataSourceContext";
import { useStageStatus } from "@/three/Stage";

function ShellNav({ activeStoreSlug }: { activeStoreSlug: string }) {
  const pathname = usePathname();
  const navRoutes: ReadonlyArray<{
    href: string;
    label: string;
    icon: IconName;
    matchToday?: boolean;
    matchTwin?: boolean;
  }> = [
    { href: "/", label: "Story", icon: "package" },
    { href: "/stores", label: "Today Preview", icon: "eye" },
    {
      href: `/stores/${encodeURIComponent(activeStoreSlug)}/today`,
      label: "Today's 20",
      icon: "clipboard-list",
      matchToday: true,
    },
    {
      href: `/stores/${encodeURIComponent(activeStoreSlug)}/twin`,
      label: "Store Twin",
      icon: "store",
      matchTwin: true,
    },
    { href: "/skeleton", label: "Shelf Table", icon: "layers" },
  ];

  return (
    <nav
      aria-label="Primary navigation"
      className="flex flex-wrap items-center gap-1.5"
    >
      {navRoutes.map((item) => {
        const isActive = item.matchToday
          ? pathname.startsWith("/stores/") && pathname.endsWith("/today")
          : item.matchTwin
            ? pathname.startsWith("/stores/") && pathname.endsWith("/twin")
            : pathname === item.href;
        return (
          <Link
            key={item.label}
            href={item.href}
            aria-current={isActive ? "page" : undefined}
            className={[
              "inline-flex min-h-[40px] items-center gap-1.5 rounded-[var(--pr-radius-md)] px-3 py-1.5 text-sm font-medium transition-colors hover:no-underline",
              isActive
                ? "border border-[var(--pr-brand-primary-border)] bg-[var(--pr-brand-primary-bg)] text-[var(--pr-brand-primary-ink)]"
                : "border border-transparent text-[var(--pr-text-secondary)] hover:bg-[var(--pr-surface-card-muted)] hover:text-[var(--pr-text-primary)]",
            ].join(" ")}
          >
            <Icon name={item.icon} size={15} />
            <span>{item.label}</span>
          </Link>
        );
      })}
    </nav>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const { active: stageActive } = useStageStatus();
  const { isDemoFallbackActive, resetSource } = useDataSource();
  const {
    source,
    stores,
    storesLoading,
    storesError,
    selectedStoreId,
    setSelectedStoreId,
    viewingAs,
    setViewingAs,
  } = useStoreShell();

  const activeStoreSlug = selectedStoreId || stores[0]?.store_id || "FX-STR-01";

  const storeOptions: SelectOption[] = stores.map((s) => ({
    value: s.store_id,
    label: `${s.store_id} — ${s.store_name}`,
    meta: `${s.store_format} · ${s.region}`,
  }));

  const roleOptions: SelectOption[] = DEMO_VIEW_ROLES.map((r) => ({
    value: r.value,
    label: r.label,
    meta: "Demo",
  }));

  const activeRoleMeta =
    DEMO_VIEW_ROLES.find((r) => r.value === viewingAs) ?? DEMO_VIEW_ROLES[0];

  function handleStoreChange(nextStoreId: string) {
    setSelectedStoreId(nextStoreId);
    if (
      typeof window !== "undefined" &&
      window.location.pathname.startsWith("/stores/")
    ) {
      if (window.location.pathname.endsWith("/today")) {
        router.push(`/stores/${encodeURIComponent(nextStoreId)}/today`);
      } else if (window.location.pathname.endsWith("/twin")) {
        router.push(`/stores/${encodeURIComponent(nextStoreId)}/twin`);
      }
    }
  }

  return (
    <div
      className={[
        "relative z-10 flex min-h-screen flex-col overflow-x-clip text-[var(--pr-text-primary)]",
        stageActive
          ? "pointer-events-none bg-transparent"
          : "bg-[var(--pr-surface-page)]",
      ].join(" ")}
    >
      {/* Top retail header (sticky on md+ viewports; flows naturally on narrow phones) */}
      <header className="pointer-events-auto z-30 border-b border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] md:sticky md:top-0">
        <div className="mx-auto flex w-full max-w-6xl flex-col gap-3 px-4 py-3 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          {/* Brand + Nav (only routes that exist) */}
          <div className="flex flex-wrap items-center justify-between gap-4">
            <Link
              href="/"
              className="flex items-center gap-2.5 text-[var(--pr-text-primary)] hover:no-underline"
            >
              <BrandBarcodeMark />
              <div className="leading-tight">
                <span className="block font-[family-name:var(--font-bricolage)] text-lg font-bold tracking-tight text-[var(--pr-text-primary)]">
                  Phantom Radar
                </span>
                <span className="block font-mono text-[10px] uppercase tracking-widest text-[var(--pr-text-muted)]">
                  Shadow Shelf Dispatch
                </span>
              </div>
            </Link>

            <Suspense
              fallback={
                <div className="h-10 w-56 rounded-[var(--pr-radius-md)] bg-[var(--pr-surface-card-muted)]" />
              }
            >
              <ShellNav activeStoreSlug={activeStoreSlug} />
            </Suspense>
          </div>

          {/* Controls: Store Switcher + Cosmetic Demo-Mode Viewing-As Selector */}
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:flex lg:items-center">
            <div className="flex min-w-0 flex-col gap-1">
              <label
                htmlFor="shell-store-switcher"
                className="flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]"
              >
                <Icon name="store" size={12} />
                <span>Store ({stores.length})</span>
              </label>
              <Select
                id="shell-store-switcher"
                ariaLabel="Select store"
                value={selectedStoreId}
                onValueChange={handleStoreChange}
                options={storeOptions}
                disabled={storesLoading || storeOptions.length === 0}
                placeholder={storesLoading ? "Loading stores…" : "Select store"}
                className="w-full min-w-0 lg:w-64"
              />
            </div>

            <div className="flex min-w-0 flex-col gap-1">
              <label
                htmlFor="shell-viewing-as"
                className="flex items-center justify-between gap-2 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]"
              >
                <span className="inline-flex items-center gap-1">
                  <Icon name="eye" size={12} />
                  <span>Viewing as</span>
                </span>
                <span className="rounded-[var(--pr-radius-sm)] bg-[var(--pr-surface-tape)] px-1.5 py-0.5 text-[9px] font-semibold text-[var(--pr-text-primary)]">
                  DEMO ONLY
                </span>
              </label>
              <Select
                id="shell-viewing-as"
                ariaLabel="Demo viewing role (cosmetic only)"
                value={viewingAs}
                onValueChange={(v) => setViewingAs(v as DemoViewRole)}
                options={roleOptions}
                className="w-full min-w-0 lg:w-48"
              />
            </div>
          </div>
        </div>

        {/* TapeStrip provenance & cosmetic demo-mode bar */}
        <TapeStrip
          icon="tag"
          label={
            source === "demo"
              ? "Demo data: synthetic, offline — bundled snapshot, zero network"
              : source === "local"
                ? "LOCAL R1 CSV MODE — static submission preview (synthetic R1 pack)"
                : "SYNTHETIC FIXTURES MODE — deterministic seeded data (no real store data)"
          }
        >
          <span data-testid="data-source-badge">
            <StickerBadge tone={source === "fixtures" ? "steel" : "amber"}>
              {source === "demo"
                ? "NEXT_PUBLIC_DATA_SOURCE=demo"
                : source === "local"
                  ? "NEXT_PUBLIC_DATA_SOURCE=local"
                  : "FIXTURES"}
            </StickerBadge>
          </span>
          {isDemoFallbackActive && (
            <button
              type="button"
              onClick={resetSource}
              className="rounded-[var(--pr-radius-sm)] border border-[var(--pr-surface-input-border)] bg-[var(--pr-surface-card)] px-2 py-0.5 font-mono text-[11px] font-semibold text-[var(--pr-text-primary)] hover:bg-[var(--pr-surface-card-muted)]"
            >
              Retry local source
            </button>
          )}
          <span className="font-mono text-[11px]">
            Cosmetic role: <strong>{activeRoleMeta.label}</strong>
          </span>
        </TapeStrip>
      </header>

      {/* Main Content */}
      <main
        className={[
          "mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6",
          stageActive ? "pointer-events-none" : "",
        ].join(" ")}
      >
        {storesError && (
          <div className="mb-4">
            <DataFallbackNotice
              title="Unable to load store directory"
              message={storesError}
            />
          </div>
        )}
        <ErrorBoundary title="Shelf display interrupted">
          {children}
        </ErrorBoundary>
      </main>

      {/* Compact retail footer */}
      <footer className="pointer-events-auto border-t border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)]">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-4 text-xs text-[var(--pr-text-muted)] sm:px-6">
          <span>
            Phantom Radar · Standalone UI preview on swappable DataProvider (
            {source})
          </span>
          <div className="flex flex-wrap items-center gap-3">
            <Link
              href="/tour"
              data-testid="footer-tour-link"
              className="inline-flex min-h-[32px] items-center gap-1 font-semibold text-[var(--pr-text-link)] underline-offset-2 hover:underline"
            >
              <Icon name="eye" size={13} />
              <span>Guided Tour</span>
            </Link>
            <span className="font-mono">{activeRoleMeta.note}</span>
          </div>
        </div>
      </footer>
    </div>
  );
}

function BrandBarcodeMark() {
  const bars = [2, 1, 3, 1, 2, 1, 2];
  let x = 0;
  const rects: { x: number; w: number }[] = [];
  bars.forEach((w, idx) => {
    if (idx % 2 === 0) rects.push({ x, w });
    x += w + 1;
  });

  return (
    <span
      aria-hidden="true"
      className="inline-flex h-9 w-9 items-center justify-center rounded-[var(--pr-radius-md)] border border-[var(--pr-brand-primary-border)] bg-[var(--pr-brand-primary-bg)]"
    >
      <svg width={x} height={18} viewBox={`0 0 ${x} 18`}>
        {rects.map((r, i) => (
          <rect
            key={i}
            x={r.x}
            y={0}
            width={r.w}
            height={18}
            fill="var(--pr-brand-primary)"
          />
        ))}
      </svg>
    </span>
  );
}
