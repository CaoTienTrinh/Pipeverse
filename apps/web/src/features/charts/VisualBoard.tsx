"use client";

import {
  AlertCircle,
  ArrowUp,
  BarChart3,
  LayoutGrid,
  RefreshCw,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { api } from "@/lib/api";
import { ChartRenderer } from "./ChartRenderer";
import type { VisualBoardItem, VisualBoardResponse, VisualBoardSection } from "./types";

const SECTION_META: Array<{
  key: VisualBoardSection;
  shortLabel: string;
  title: string;
  description: string;
}> = [
  {
    key: "overview",
    shortLabel: "Toàn bảng",
    title: "1. Bức tranh Toàn bảng",
    description:
      "Bản đồ dữ liệu thiếu, ma trận tương quan giữa các biến số và thang đo khảo sát.",
  },
  {
    key: "relationships",
    shortLabel: "Đa biến",
    title: "2. Quan hệ Đa biến Tiêu biểu",
    description:
      "Cặp biến tương quan mạnh nhất (Scatter + OLS), chuỗi thời gian (Brush Zoom), BoxPlot phân nhóm, Heatmap chéo và Treemap.",
  },
  {
    key: "distributions",
    shortLabel: "Chi tiết cột",
    title: "3. Phân phối Chi tiết Từng cột",
    description:
      "Histogram & QQ-Plot cho biến số, Donut cho boolean và Bar Chart cho cột phân loại / địa lý (tự bỏ qua cột ID & văn bản dài).",
  },
];

/**
 * Promote a lone trailing 1-column card to span 2 columns so the 2-col grid has no empty half-rows.
 */
function balanceSectionGrid(
  items: VisualBoardItem[],
): Array<VisualBoardItem & { effectiveSpan: 1 | 2 }> {
  let colCursor = 0;
  const mapped = items.map((item) => {
    const rawSpan: 1 | 2 = item.span === 2 ? 2 : 1;
    if (rawSpan === 2 && colCursor % 2 === 1) {
      colCursor += 1;
    }
    colCursor += rawSpan;
    return { ...item, effectiveSpan: rawSpan };
  });

  if (mapped.length > 0 && mapped[mapped.length - 1].effectiveSpan === 1 && colCursor % 2 === 1) {
    mapped[mapped.length - 1] = { ...mapped[mapped.length - 1], effectiveSpan: 2 };
  }
  return mapped;
}

export function VisualBoard({
  datasetId,
  versionId,
  revision = 0,
  focusTarget,
  onClearFocus,
}: {
  datasetId: string;
  versionId?: string | null;
  revision?: number;
  focusTarget?: { column: string; seq: number } | null;
  onClearFocus?: () => void;
}) {
  const topRef = useRef<HTMLDivElement>(null);
  const reqSeqRef = useRef(0);
  const cardRefs = useRef<Map<string, HTMLDivElement>>(new Map());

  const [board, setBoard] = useState<VisualBoardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadBoard = useCallback(async () => {
    const seq = ++reqSeqRef.current;
    setLoading(true);
    setError(null);
    try {
      const res = await api.getVisualBoard(datasetId);
      if (seq === reqSeqRef.current) {
        setBoard(res);
      }
    } catch (err) {
      if (seq === reqSeqRef.current) {
        setError(
          err instanceof Error
            ? err.message
            : "Không tải được toàn cảnh biểu đồ D3",
        );
      }
    } finally {
      if (seq === reqSeqRef.current) {
        setLoading(false);
      }
    }
  }, [datasetId]);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) void loadBoard();
    });
    return () => {
      active = false;
    };
  }, [loadBoard, versionId, revision]);

  const focusColumn = focusTarget?.column ?? null;

  // Scroll after tab switch & DOM layout settle using double rAF
  useEffect(() => {
    if (!focusTarget || !board) return;
    const col = focusTarget.column;
    const targetItem =
      board.items.find((it) => it.columnRef === col) ??
      board.items.find((it) =>
        it.payload.columns.some((c) => c.name === col),
      );
    if (!targetItem) return;

    let raf2 = 0;
    const raf1 = requestAnimationFrame(() => {
      raf2 = requestAnimationFrame(() => {
        const el = cardRefs.current.get(targetItem.id);
        if (el) {
          el.scrollIntoView({ behavior: "smooth", block: "center" });
        }
      });
    });
    return () => {
      cancelAnimationFrame(raf1);
      cancelAnimationFrame(raf2);
    };
  }, [focusTarget, board]);

  const balancedBySection = useMemo(() => {
    if (!board) return new Map<VisualBoardSection, Array<VisualBoardItem & { effectiveSpan: 1 | 2 }>>();
    const map = new Map<VisualBoardSection, Array<VisualBoardItem & { effectiveSpan: 1 | 2 }>>();
    for (const sec of SECTION_META) {
      const filtered = board.items.filter((it) => it.section === sec.key);
      if (filtered.length > 0) {
        map.set(sec.key, balanceSectionGrid(filtered));
      }
    }
    return map;
  }, [board]);

  function scrollToSection(sectionKey: VisualBoardSection) {
    const el = document.getElementById(`vb-section-${sectionKey}`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  return (
    <div ref={topRef} className="space-y-6">
      {/* Sticky Quick Navigation & Summary Header (Zero Filters) */}
      <div className="sticky top-[57px] z-20 rounded-xl border border-border bg-card/95 p-4 shadow-sm backdrop-blur supports-[backdrop-filter]:bg-card/85">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="inline-flex size-8 items-center justify-center rounded-lg bg-primary/10 text-primary">
              <LayoutGrid className="size-4" />
            </span>
            <div>
              <h2 className="text-sm font-semibold tracking-tight">
                Toàn cảnh Trực quan D3.js
              </h2>
              <p className="text-xs text-muted-foreground">
                Hiển thị đồng thời toàn bộ góc nhìn — không cần lọc thủ công.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {board && (
              <>
                <Badge variant="secondary" className="font-normal">
                  {board.totalCharts} biểu đồ
                </Badge>
                <Badge variant="outline" className="font-normal">
                  {board.totalColumnsCovered}/{board.datasetCols} cột
                </Badge>
              </>
            )}

            {focusColumn && onClearFocus && (
              <Button
                size="xs"
                variant="secondary"
                className="border border-sky-500/40 bg-sky-500/10 text-sky-300 hover:bg-sky-500/20"
                onClick={onClearFocus}
              >
                Cột: {focusColumn}
                <X className="size-3" />
              </Button>
            )}

            <Button
              size="xs"
              variant="outline"
              disabled={loading}
              onClick={() => void loadBoard()}
            >
              <RefreshCw
                className={`size-3.5 ${loading ? "animate-spin" : ""}`}
              />
              Làm mới
            </Button>
          </div>
        </div>

        {board && board.items.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2.5">
            <div className="flex flex-wrap items-center gap-1.5">
              {SECTION_META.map((sec) => {
                const count = balancedBySection.get(sec.key)?.length ?? 0;
                if (count === 0) return null;
                return (
                  <Button
                    key={sec.key}
                    size="xs"
                    variant="ghost"
                    className="h-7 rounded-full px-2.5 text-xs text-muted-foreground hover:text-foreground"
                    onClick={() => scrollToSection(sec.key)}
                  >
                    {sec.shortLabel}
                    <span className="ml-1 rounded-full bg-muted px-1.5 py-0 text-[10px] text-foreground">
                      {count}
                    </span>
                  </Button>
                );
              })}
            </div>

            <Button
              size="xs"
              variant="ghost"
              className="h-7 text-xs text-muted-foreground"
              onClick={() =>
                topRef.current?.scrollIntoView({
                  behavior: "smooth",
                  block: "start",
                })
              }
            >
              <ArrowUp className="size-3" />
              Đầu trang
            </Button>
          </div>
        )}
      </div>

      {/* Dashboard Skeleton Loading State */}
      {loading && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <Card className="lg:col-span-2">
            <CardHeader className="space-y-2">
              <div className="h-4 w-56 animate-pulse rounded bg-muted" />
              <div className="h-3 w-80 animate-pulse rounded bg-muted/60" />
            </CardHeader>
            <CardContent>
              <div className="h-64 w-full animate-pulse rounded-lg bg-muted/40" />
            </CardContent>
          </Card>
          {[0, 1].map((idx) => (
            <Card key={idx}>
              <CardHeader className="space-y-2">
                <div className="h-4 w-44 animate-pulse rounded bg-muted" />
                <div className="h-3 w-64 animate-pulse rounded bg-muted/60" />
              </CardHeader>
              <CardContent>
                <div className="h-60 w-full animate-pulse rounded-lg bg-muted/40" />
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {error && !loading && (
        <Alert variant="destructive">
          <AlertCircle className="size-4" />
          <AlertTitle>Không thể tải Bảng Toàn cảnh Trực quan</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {board && !loading && !error && board.items.length === 0 && (
        <Card>
          <CardContent className="flex h-48 flex-col items-center justify-center gap-2 text-sm text-muted-foreground">
            <BarChart3 className="size-5" />
            <span>
              Chưa có cột dữ liệu phù hợp để tự động dựng biểu đồ trực quan.
            </span>
          </CardContent>
        </Card>
      )}

      {board &&
        !loading &&
        !error &&
        SECTION_META.map((sec) => {
          const sectionItems = balancedBySection.get(sec.key);
          if (!sectionItems || sectionItems.length === 0) return null;

          return (
            <section
              key={sec.key}
              id={`vb-section-${sec.key}`}
              className="space-y-4 scroll-mt-36"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-border/80 pb-2">
                <div>
                  <h3 className="text-base font-semibold tracking-tight">
                    {sec.title}
                  </h3>
                  <p className="text-xs text-muted-foreground">
                    {sec.description}
                  </p>
                </div>
                <Badge variant="outline" className="text-[11px] font-normal">
                  {sectionItems.length} biểu đồ
                </Badge>
              </div>

              <div className="grid grid-cols-1 items-stretch gap-5 lg:grid-cols-2">
                {sectionItems.map((item) => {
                  const isFocused =
                    Boolean(focusColumn) && item.columnRef === focusColumn;

                  return (
                    <div
                      key={item.id}
                      ref={(node) => {
                        if (node) {
                          cardRefs.current.set(item.id, node);
                        } else {
                          cardRefs.current.delete(item.id);
                        }
                      }}
                      className={`flex flex-col ${
                        item.effectiveSpan === 2 ? "lg:col-span-2" : ""
                      } ${
                        isFocused
                          ? "rounded-xl ring-2 ring-sky-400/80 ring-offset-2 ring-offset-background"
                          : ""
                      }`}
                    >
                      <ChartRenderer payload={item.payload} />
                    </div>
                  );
                })}
              </div>
            </section>
          );
        })}
    </div>
  );
}
