"use client";

import type { CatalogCategory, CatalogDatasetItem } from "@pipeverse/contracts";
import {
  BookOpen,
  CalendarClock,
  ChevronDown,
  ChevronUp,
  Database,
  Globe2,
  Loader2,
  Plus,
  Search,
  ShieldCheck,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api } from "@/lib/api";

const CATEGORY_LABELS: Record<"all" | CatalogCategory, string> = {
  all: "Tất cả danh mục",
  domain_demo: "Demo theo ngành",
  public_benchmark: "Thống kê chuẩn đối chiếu",
  reference: "Dữ liệu tham chiếu",
};

const FREQUENCY_LABELS: Record<string, string> = {
  static: "Tĩnh (Kiểm soát)",
  daily: "Hằng ngày",
  monthly: "Hằng tháng",
  annual: "Hằng năm",
};

export function CatalogBrowser({
  isAuthenticated,
  onImported,
}: {
  isAuthenticated: boolean;
  onImported?: () => void;
}) {
  const router = useRouter();
  const [items, setItems] = useState<CatalogDatasetItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedCategory, setSelectedCategory] = useState<
    "all" | CatalogCategory
  >("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [expandedSlug, setExpandedSlug] = useState<string | null>(null);
  const [importingSlug, setImportingSlug] = useState<string | null>(null);

  const loadCatalog = useCallback(async () => {
    setLoading(true);
    try {
      setError(null);
      const res = await api.listCatalog();
      setItems(res.items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Không tải được Data Catalog",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.resolve().then(() => {
      if (!cancelled) void loadCatalog();
    });
    return () => {
      cancelled = true;
    };
  }, [loadCatalog]);

  const filteredItems = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return items.filter((item) => {
      if (selectedCategory !== "all" && item.category !== selectedCategory) {
        return false;
      }
      if (!q) return true;
      return (
        item.name.toLowerCase().includes(q) ||
        item.summary.toLowerCase().includes(q) ||
        item.domain.toLowerCase().includes(q) ||
        item.tags.some((t) => t.toLowerCase().includes(q))
      );
    });
  }, [items, selectedCategory, searchQuery]);

  async function handleImport(slug: string) {
    if (!isAuthenticated) {
      router.push("/login");
      return;
    }
    setImportingSlug(slug);
    setError(null);
    try {
      const res = await api.importCatalogDataset(slug);
      onImported?.();
      router.push(`/datasets/${res.datasetId}`);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Không thể thêm dataset vào workspace",
      );
      setImportingSlug(null);
    }
  }

  return (
    <Card>
      <CardHeader className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2 text-base">
              <BookOpen className="size-4 text-primary" />
              Data Catalog v1 — Dữ liệu Chuẩn hóa & Tham chiếu ({items.length})
            </CardTitle>
            <CardDescription className="mt-1">
              Mỗi bộ dữ liệu đi kèm nguồn gốc, giấy phép sử dụng, độ phủ thời
              gian/địa lý, từ điển cột và có thể thêm thẳng vào Workspace bằng
              1 click.
            </CardDescription>
          </div>

          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 size-3.5 text-muted-foreground" />
            <Input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Tìm OHLCV, Likert, tỉnh thành..."
              className="h-8 pl-8 text-xs"
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {(
            [
              "all",
              "domain_demo",
              "public_benchmark",
              "reference",
            ] as const
          ).map((cat) => (
            <Button
              key={cat}
              type="button"
              size="xs"
              variant={selectedCategory === cat ? "default" : "outline"}
              onClick={() => setSelectedCategory(cat)}
            >
              {CATEGORY_LABELS[cat]}
            </Button>
          ))}
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {error && (
          <Alert variant="destructive">
            <AlertDescription className="text-xs">{error}</AlertDescription>
          </Alert>
        )}

        {loading ? (
          <div className="flex items-center gap-2 py-6 text-xs text-muted-foreground">
            <Loader2 className="size-4 animate-spin" />
            Đang đồng bộ danh mục dữ liệu chuẩn...
          </div>
        ) : filteredItems.length === 0 ? (
          <p className="py-4 text-xs text-muted-foreground">
            Không tìm thấy bộ dữ liệu phù hợp với bộ lọc hiện tại.
          </p>
        ) : (
          <div className="grid gap-4 lg:grid-cols-2">
            {filteredItems.map((item) => {
              const isExpanded = expandedSlug === item.slug;
              const isImporting = importingSlug === item.slug;

              return (
                <div
                  key={item.slug}
                  className="flex flex-col justify-between rounded-xl border border-border bg-muted/20 p-4 transition-colors hover:border-primary/40"
                >
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge variant="secondary" className="text-[10px]">
                          {CATEGORY_LABELS[item.category]}
                        </Badge>
                        <Badge
                          variant="outline"
                          className="font-mono text-[10px] uppercase"
                        >
                          {item.datasetKind}
                        </Badge>
                        <span className="text-[11px] text-muted-foreground">
                          {item.rows.toLocaleString()} dòng × {item.cols} cột
                        </span>
                      </div>

                      <Badge
                        variant="outline"
                        className="border-emerald-500/35 bg-emerald-500/10 text-[10px] text-emerald-400"
                      >
                        <ShieldCheck className="mr-1 size-3" />
                        {item.license.split(" ")[0]}
                      </Badge>
                    </div>

                    <div>
                      <h3 className="text-sm font-semibold leading-snug">
                        {item.name}
                      </h3>
                      <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                        {item.summary}
                      </p>
                    </div>

                    <div className="grid gap-1.5 rounded-lg border border-border/60 bg-background/50 p-2.5 text-[11px] text-muted-foreground sm:grid-cols-2">
                      <div className="flex items-center gap-1.5">
                        <Database className="size-3 shrink-0 text-foreground/70" />
                        <span className="truncate" title={item.sourceName}>
                          Nguồn: {item.sourceName}
                        </span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <CalendarClock className="size-3 shrink-0 text-foreground/70" />
                        <span className="truncate">
                          Cập nhật:{" "}
                          {FREQUENCY_LABELS[item.updateFrequency] ??
                            item.updateFrequency}
                        </span>
                      </div>
                      {item.coverageGeo && (
                        <div className="flex items-center gap-1.5">
                          <Globe2 className="size-3 shrink-0 text-foreground/70" />
                          <span className="truncate">{item.coverageGeo}</span>
                        </div>
                      )}
                      {item.coverageTemporal && (
                        <div className="flex items-center gap-1.5">
                          <span className="truncate">
                            Độ phủ: {item.coverageTemporal}
                          </span>
                        </div>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-1">
                      <span className="mr-1 text-[10px] text-muted-foreground">
                        Tool gợi ý:
                      </span>
                      {item.recommendedTools.map((tool) => (
                        <code
                          key={tool}
                          className="rounded bg-muted px-1.5 py-0.5 font-mono text-[10px] text-foreground/90"
                        >
                          {tool}
                        </code>
                      ))}
                    </div>

                    {isExpanded && (
                      <div className="space-y-2 rounded-lg border border-border bg-background/80 p-3">
                        <p className="text-xs text-muted-foreground">
                          {item.description}
                        </p>
                        <div className="text-[11px] font-medium">
                          Từ điển cột ({item.columnDictionary.length} cột)
                        </div>
                        <div className="max-h-56 overflow-auto rounded border border-border/60">
                          <Table>
                            <TableHeader>
                              <TableRow>
                                <TableHead className="h-7 text-[10px]">
                                  Cột
                                </TableHead>
                                <TableHead className="h-7 text-[10px]">
                                  Kiểu
                                </TableHead>
                                <TableHead className="h-7 text-[10px]">
                                  Ý nghĩa & Đơn vị
                                </TableHead>
                              </TableRow>
                            </TableHeader>
                            <TableBody>
                              {item.columnDictionary.map((col) => (
                                <TableRow key={col.name}>
                                  <TableCell className="py-1.5 font-mono text-[11px] font-medium">
                                    {col.name}
                                  </TableCell>
                                  <TableCell className="py-1.5 text-[10px] text-muted-foreground">
                                    {col.semanticType}
                                    {col.subType ? `/${col.subType}` : ""}
                                  </TableCell>
                                  <TableCell className="py-1.5 text-[11px] text-muted-foreground">
                                    {col.description}
                                    {col.unit ? ` (${col.unit})` : ""}
                                  </TableCell>
                                </TableRow>
                              ))}
                            </TableBody>
                          </Table>
                        </div>
                      </div>
                    )}
                  </div>

                  <div className="mt-4 flex items-center justify-between gap-2 border-t border-border/60 pt-3">
                    <Button
                      type="button"
                      variant="ghost"
                      size="xs"
                      onClick={() =>
                        setExpandedSlug(isExpanded ? null : item.slug)
                      }
                    >
                      {isExpanded ? (
                        <>
                          <ChevronUp className="size-3.5" />
                          Thu gọn từ điển cột
                        </>
                      ) : (
                        <>
                          <ChevronDown className="size-3.5" />
                          Xem từ điển cột ({item.columnDictionary.length})
                        </>
                      )}
                    </Button>

                    <Button
                      type="button"
                      size="sm"
                      disabled={Boolean(importingSlug)}
                      onClick={() => void handleImport(item.slug)}
                    >
                      {isImporting ? (
                        <>
                          <Loader2 className="size-3.5 animate-spin" />
                          Đang khởi tạo Parquet...
                        </>
                      ) : (
                        <>
                          <Plus className="size-3.5" />
                          {isAuthenticated
                            ? "Thêm vào Workspace"
                            : "Đăng nhập để dùng"}
                        </>
                      )}
                    </Button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
