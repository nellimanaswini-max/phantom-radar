"use client";

/**
 * SalesVsStockChart — tree-shaken ECharts visualization of daily units sold,
 * expected rate, on-hand stock, promo bands, silent stretch, and onset window.
 *
 * Includes touch-enabled pan/zoom (`dataZoom`), `prefers-reduced-motion`
 * awareness, zero hardcoded colour literals (reads CSS vars from document),
 * and an accessible Data Table toggle for screen-reader & keyboard parity.
 */
import * as echarts from "echarts/core";
import {
  BarChart,
  type BarSeriesOption,
  LineChart,
  type LineSeriesOption,
} from "echarts/charts";
import {
  DataZoomComponent,
  GridComponent,
  LegendComponent,
  MarkAreaComponent,
  MarkLineComponent,
  TooltipComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/Button";
import { Icon } from "@/components/ui/Icon";
import type { SkuSeriesResponse } from "@/lib/data/schemas";

echarts.use([
  BarChart,
  LineChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  DataZoomComponent,
  MarkAreaComponent,
  MarkLineComponent,
  CanvasRenderer,
]);

interface SalesVsStockChartProps {
  series: SkuSeriesResponse;
}

function readThemeColor(varName: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  const val = getComputedStyle(document.documentElement)
    .getPropertyValue(varName)
    .trim();
  return val || fallback;
}

export function SalesVsStockChart({ series }: SalesVsStockChartProps) {
  const [viewMode, setViewMode] = useState<"chart" | "table">("chart");
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);

  const summary = useMemo(() => {
    const pts = series.points;
    const totalSold = pts.reduce((acc, p) => acc + (p.units_sold ?? 0), 0);
    const promoDays = pts.filter((p) => p.on_promo).length;
    const latestStock = pts[pts.length - 1]?.on_hand ?? null;
    return {
      count: pts.length,
      totalSold,
      promoDays,
      latestStock,
      startDate: pts[0]?.date ?? "—",
      endDate: pts[pts.length - 1]?.date ?? "—",
    };
  }, [series]);

  useEffect(() => {
    if (viewMode !== "chart" || !containerRef.current) return;

    const el = containerRef.current;
    const instance = echarts.init(el, undefined, { renderer: "canvas" });
    chartRef.current = instance;

    const reducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const cPrimary = readThemeColor("--pr-brand-primary", "");
    const cPrimaryBg = readThemeColor("--pr-brand-primary-bg", "");
    const cInk = readThemeColor("--pr-text-primary", "");
    const cMuted = readThemeColor("--pr-text-muted", "");
    const cPhantom = readThemeColor("--pr-signal-phantom-fg", "");
    const cPhantomBg = readThemeColor("--pr-signal-phantom-bg", "");
    const cDelisted = readThemeColor("--pr-signal-delisted-fg", "");
    const cTape = readThemeColor("--pr-surface-tape", "");
    const cBorder = readThemeColor("--pr-surface-card-border", "");
    const cCard = readThemeColor("--pr-surface-card", "");

    const dates = series.points.map((p) => p.date);
    const actualSold = series.points.map((p) => p.units_sold);
    const expectedUnits = series.points.map((p) => p.expected_units);
    const onHand = series.points.map((p) => p.on_hand);
    const hasExpected = expectedUnits.some((v) => v !== null);

    // Promo highlight bands + silent tail + onset window markAreas (non-overlapping labels)
    const markAreaData: Array<
      [
        {
          name?: string;
          xAxis: string;
          itemStyle?: { color: string; opacity?: number };
          label?: {
            show?: boolean;
            position?: "insideTopLeft" | "insideBottomRight" | "top";
            color?: string;
            fontSize?: number;
          };
        },
        { xAxis: string },
      ]
    > = [];

    let promoLabelShown = false;
    series.points.forEach((pt) => {
      if (pt.on_promo) {
        markAreaData.push([
          {
            name: promoLabelShown ? "" : "Promo",
            xAxis: pt.date,
            itemStyle: { color: cTape, opacity: 0.65 },
            label: {
              show: !promoLabelShown,
              position: "insideTopLeft",
              color: cMuted,
              fontSize: 10,
            },
          },
          { xAxis: pt.date },
        ]);
        promoLabelShown = true;
      }
    });

    if (series.onset_window && dates.length > 0) {
      const startIdx = dates.findIndex(
        (d) => d >= series.onset_window!.earliest,
      );
      const endIdx = dates.findIndex((d) => d >= series.onset_window!.latest);
      const resolvedStart = startIdx >= 0 ? dates[startIdx] : dates[0];
      const resolvedEnd = endIdx >= 0 ? dates[endIdx] : dates[dates.length - 1];
      markAreaData.push([
        {
          name: "",
          xAxis: resolvedStart,
          itemStyle: { color: cPhantomBg, opacity: 0.7 },
          label: { show: false },
        },
        { xAxis: resolvedEnd },
      ]);
    }

    if (series.silent_days && series.silent_days > 0 && dates.length > 0) {
      const silentStartIdx = Math.max(0, dates.length - series.silent_days);
      markAreaData.push([
        {
          name: "Silent",
          xAxis: dates[silentStartIdx],
          itemStyle: { color: cPhantomBg, opacity: 0.45 },
          label: {
            show: true,
            position: "insideBottomRight",
            color: cPhantom,
            fontSize: 10,
          },
        },
        { xAxis: dates[dates.length - 1] },
      ]);
    }

    const markLines: Array<{ name: string; xAxis: string }> = [];
    if (
      series.onset_window &&
      dates.includes(series.onset_window.most_likely)
    ) {
      markLines.push({
        name: "Most likely onset",
        xAxis: series.onset_window.most_likely,
      });
    }

    const chartSeries: Array<BarSeriesOption | LineSeriesOption> = [
      {
        name: "Units Sold",
        type: "bar",
        yAxisIndex: 0,
        data: actualSold,
        itemStyle: { color: cPrimary, borderRadius: [3, 3, 0, 0] },
        markArea:
          markAreaData.length > 0
            ? { silent: true, data: markAreaData }
            : undefined,
        markLine:
          markLines.length > 0
            ? {
                symbol: ["none", "none"],
                lineStyle: { color: cPhantom, type: "dashed", width: 1.5 },
                label: {
                  formatter: "Onset",
                  color: cPhantom,
                  fontSize: 10,
                  position: "insideEndTop",
                },
                data: markLines,
              }
            : undefined,
      },
      {
        name: "On-Hand Stock",
        type: "line",
        yAxisIndex: 1,
        step: "end",
        smooth: false,
        symbolSize: 4,
        data: onHand,
        lineStyle: { color: cDelisted, width: 2.2 },
        itemStyle: { color: cDelisted },
      },
    ];

    if (hasExpected) {
      chartSeries.push({
        name: "Expected Sales",
        type: "line",
        yAxisIndex: 0,
        symbol: "none",
        smooth: true,
        data: expectedUnits,
        lineStyle: { color: cInk, type: "dashed", width: 1.6 },
        itemStyle: { color: cInk },
      });
    }

    instance.setOption({
      animation: !reducedMotion,
      backgroundColor: cCard,
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "cross" },
      },
      legend: {
        top: 0,
        textStyle: { color: cInk, fontSize: 11 },
      },
      grid: {
        left: 44,
        right: 48,
        top: 46,
        bottom: 64,
      },
      xAxis: {
        type: "category",
        data: dates,
        axisLine: { lineStyle: { color: cBorder } },
        axisLabel: { color: cMuted, fontSize: 10 },
      },
      yAxis: [
        {
          type: "value",
          name: "Units/d",
          nameTextStyle: { color: cMuted, fontSize: 10 },
          splitLine: { lineStyle: { color: cBorder } },
          axisLabel: { color: cMuted, fontSize: 10 },
        },
        {
          type: "value",
          name: "Stock",
          nameTextStyle: { color: cMuted, fontSize: 10 },
          splitLine: { show: false },
          axisLabel: { color: cMuted, fontSize: 10 },
        },
      ],
      dataZoom: [
        {
          type: "inside",
          xAxisIndex: 0,
          zoomOnMouseWheel: true,
          moveOnMouseMove: true,
          moveOnMouseTouch: true,
          preventDefaultMouseMove: true,
        },
        {
          type: "slider",
          xAxisIndex: 0,
          height: 20,
          bottom: 8,
          borderColor: cBorder,
          fillerColor: cPrimaryBg,
          handleStyle: { color: cPrimary, borderColor: cPrimary },
          dataBackground: {
            lineStyle: { color: cMuted },
            areaStyle: { color: cBorder },
          },
          selectedDataBackground: {
            lineStyle: { color: cPrimary },
            areaStyle: { color: cPrimaryBg },
          },
          textStyle: { color: cMuted, fontSize: 10 },
        },
      ],
      series: chartSeries,
    });

    const observer = new ResizeObserver(() => {
      instance.resize();
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
      instance.dispose();
      chartRef.current = null;
    };
  }, [series, viewMode]);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-[var(--pr-text-secondary)]">
          Window {summary.startDate} to {summary.endDate} · {summary.totalSold}{" "}
          sold · {summary.promoDays} promo days · latest stock{" "}
          {summary.latestStock ?? "N/A"}. Pinch or drag to pan &amp; zoom.
        </p>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() =>
            setViewMode((prev) => (prev === "chart" ? "table" : "chart"))
          }
          aria-pressed={viewMode === "table"}
        >
          <Icon name="sliders" size={14} />
          <span>{viewMode === "chart" ? "Data table view" : "Chart view"}</span>
        </Button>
      </div>

      {viewMode === "chart" ? (
        <div
          key="chart"
          ref={containerRef}
          data-testid="sku-sales-stock-chart"
          role="img"
          aria-label={`Sales versus stock chart for ${series.sku_id}: ${summary.totalSold} units sold over ${summary.count} days, latest stock ${summary.latestStock ?? "unknown"}.`}
          className="h-72 w-full touch-pan-y rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)]"
        />
      ) : (
        <div
          key="table"
          className="max-h-72 overflow-auto rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)]"
        >
          <table
            data-testid="sku-series-table"
            className="w-full border-collapse text-left text-xs"
          >
            <thead className="sticky top-0 border-b border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card-muted)] font-mono uppercase text-[var(--pr-text-muted)]">
              <tr>
                <th className="px-3 py-2">Date</th>
                <th className="px-3 py-2">Units Sold</th>
                <th className="px-3 py-2">Expected</th>
                <th className="px-3 py-2">On Hand</th>
                <th className="px-3 py-2">Promo</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--pr-surface-card-border)] font-mono">
              {series.points.map((pt) => (
                <tr key={pt.date}>
                  <td className="px-3 py-1.5">{pt.date}</td>
                  <td className="px-3 py-1.5">{pt.units_sold ?? "—"}</td>
                  <td className="px-3 py-1.5">
                    {pt.expected_units !== null
                      ? pt.expected_units.toFixed(2)
                      : "—"}
                  </td>
                  <td className="px-3 py-1.5">{pt.on_hand ?? "—"}</td>
                  <td className="px-3 py-1.5">{pt.on_promo ? "Yes" : "No"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
