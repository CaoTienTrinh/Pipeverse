"use client";

import type {
  ChartPayload,
  CleaningActionType,
  CleaningStep,
  CleaningStrategy,
  DatasetProfile,
  DatasetVersionItem,
  ProfileWarning,
} from "@pipeverse/contracts";
import {
  AlertCircle,
  CheckCircle2,
  History,
  Loader2,
  RotateCcw,
  Sparkles,
  Wrench,
} from "lucide-react";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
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
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ChartRenderer } from "@/features/charts/ChartRenderer";
import { api, type DatasetColumnItem } from "@/lib/api";

const ACTION_OPTIONS: Array<{ value: CleaningActionType; label: string }> = [
  { value: "fill_missing", label: "Điền / Xóa giá trị thiếu" },
  { value: "handle_outliers", label: "Xử lý ngoại lệ IQR (cột số)" },
  { value: "normalize_column", label: "Chuẩn hóa chuỗi / Ép kiểu" },
  { value: "drop_duplicates", label: "Xóa dòng trùng lặp" },
  { value: "drop_columns", label: "Loại bỏ cột" },
];

const STRATEGY_BY_ACTION: Record<
  CleaningActionType,
  Array<{ value: CleaningStrategy; label: string }>
> = {
  fill_missing: [
    { value: "median", label: "Điền Trung vị (Median — cột số)" },
    { value: "mean", label: "Điền Trung bình (Mean — cột số)" },
    { value: "mode", label: "Điền giá trị phổ biến nhất (Mode)" },
    { value: "forward_fill", label: "Điền nối tiếp (Forward Fill)" },
    { value: "constant", label: "Điền giá trị hằng số..." },
    { value: "drop_rows", label: "Xóa các dòng bị thiếu ở cột này" },
  ],
  handle_outliers: [
    { value: "clip_iqr", label: "Kẹp về biên 1.5 × IQR (Clip)" },
    { value: "remove_iqr", label: "Xóa các dòng ngoại lệ" },
  ],
  normalize_column: [
    { value: "trim", label: "Cắt khoảng trắng thừa (Trim)" },
    { value: "lowercase", label: "Chuyển chữ thường (lowercase)" },
    { value: "uppercase", label: "Chuyển chữ hoa (UPPERCASE)" },
    { value: "cast_numeric", label: "Chuẩn hóa sang Số (bỏ dấu phẩy)" },
    { value: "cast_datetime", label: "Chuẩn hóa sang Ngày giờ" },
  ],
  drop_duplicates: [],
  drop_columns: [],
};

function describeStep(step: CleaningStep): string {
  switch (step.action) {
    case "drop_duplicates":
      return step.column
        ? `Xóa trùng theo cột '${step.column}'`
        : "Xóa các dòng trùng lặp hoàn toàn";
    case "drop_columns": {
      const cols = step.columns?.length
        ? step.columns.join(", ")
        : step.column ?? "";
      return `Xóa cột '${cols}'`;
    }
    case "fill_missing":
      if (step.strategy === "drop_rows") {
        return `Xóa dòng thiếu ở '${step.column}'`;
      }
      if (step.strategy === "constant") {
        return `Điền thiếu '${step.column}' = "${step.constantValue ?? ""}"`;
      }
      return `Điền thiếu '${step.column}' (${step.strategy ?? "median"})`;
    case "handle_outliers":
      return step.strategy === "remove_iqr"
        ? `Loại bỏ ngoại lệ IQR ở '${step.column}'`
        : `Kẹp ngoại lệ 1.5×IQR ở '${step.column}'`;
    case "normalize_column":
      return `Chuẩn hóa '${step.column}' (${step.strategy ?? "trim"})`;
    default:
      return step.action;
  }
}

function describeVersionOrigin(v: DatasetVersionItem): string {
  if (!v.parentVersionId || !v.createdByStep) {
    return "Dữ liệu gốc ban đầu (Upload CSV)";
  }
  const rep = v.createdByStep;
  const stepText = Array.isArray(rep.steps)
    ? rep.steps.map(describeStep).join(" + ")
    : "Làm sạch dữ liệu";
  const rowDelta =
    typeof rep.rowsBefore === "number" && typeof rep.rowsAfter === "number"
      ? ` (${rep.rowsBefore} → ${rep.rowsAfter} dòng)`
      : "";
  return `${rep.note ? `${rep.note}: ` : ""}${stepText}${rowDelta}`;
}

export function QualityCleaningPanel({
  datasetId,
  versionId,
  columns,
  profile,
  onVersionChanged,
}: {
  datasetId: string;
  versionId?: string | null;
  columns: DatasetColumnItem[];
  profile: DatasetProfile | null;
  onVersionChanged: () => Promise<void>;
}) {
  const [versions, setVersions] = useState<DatasetVersionItem[]>([]);
  const [loadingVersions, setLoadingVersions] = useState(true);
  const [missingMatrix, setMissingMatrix] = useState<ChartPayload | null>(null);

  const [busyMessage, setBusyMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Custom step form state
  const [action, setAction] = useState<CleaningActionType>("fill_missing");
  const [targetCol, setTargetCol] = useState<string>(columns[0]?.name ?? "");
  const [strategy, setStrategy] = useState<CleaningStrategy>("median");
  const [constantValue, setConstantValue] = useState<string>("");
  const [note, setNote] = useState<string>("");

  const columnMap = useMemo(
    () => new Map(columns.map((c) => [c.name, c])),
    [columns],
  );

  const effectiveTargetCol = columnMap.has(targetCol)
    ? targetCol
    : (columns[0]?.name ?? "");
  const strategies = STRATEGY_BY_ACTION[action];
  const effectiveStrategy = strategies.some((s) => s.value === strategy)
    ? strategy
    : (strategies[0]?.value ?? strategy);

  const loadVersions = useCallback(async () => {
    setLoadingVersions(true);
    try {
      const res = await api.listDatasetVersions(datasetId);
      setVersions(res.versions);
    } catch {
      // ignore transient error
    } finally {
      setLoadingVersions(false);
    }
  }, [datasetId]);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) void loadVersions();
    });
    return () => {
      active = false;
    };
  }, [loadVersions]);

  useEffect(() => {
    let active = true;
    api
      .createChart(datasetId, { kind: "missing_matrix", columns: [] })
      .then((res) => {
        if (active) setMissingMatrix(res);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [datasetId, versionId]);

  async function executeCleaningSteps(steps: CleaningStep[], stepNote?: string) {
    setError(null);
    setBusyMessage("Đang chạy làm sạch trên Python Arq & tạo Version Parquet mới...");
    try {
      const { jobId } = await api.cleanDataset(datasetId, {
        steps,
        note: stepNote,
      });

      for (let i = 0; i < 35; i++) {
        await new Promise((r) => setTimeout(r, 700));
        const job = await api.getJob(jobId);
        if (job.status === "COMPLETED") {
          await Promise.all([onVersionChanged(), loadVersions()]);
          setBusyMessage(null);
          return;
        }
        if (job.status === "FAILED") {
          throw new Error(job.error || "Bước làm sạch thất bại");
        }
      }

      await Promise.all([onVersionChanged(), loadVersions()]);
      setBusyMessage(null);
    } catch (err) {
      setBusyMessage(null);
      setError(err instanceof Error ? err.message : "Không thể thực hiện làm sạch");
    }
  }

  async function handleActivateVersion(versionId: string, versionNumber: number) {
    setError(null);
    setBusyMessage(`Đang chuyển về phiên bản v${versionNumber}...`);
    try {
      await api.activateDatasetVersion(datasetId, versionId);
      await Promise.all([onVersionChanged(), loadVersions()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể khôi phục phiên bản");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleCustomSubmit(e: FormEvent) {
    e.preventDefault();
    const needsColumn = action !== "drop_duplicates";
    if (needsColumn && !effectiveTargetCol) return;

    const step: CleaningStep = {
      action,
      ...(action === "drop_columns"
        ? { columns: [effectiveTargetCol] }
        : needsColumn
          ? { column: effectiveTargetCol }
          : {}),
      ...(strategies.length > 0 ? { strategy: effectiveStrategy } : {}),
      ...(action === "fill_missing" && effectiveStrategy === "constant"
        ? { constantValue }
        : {}),
    };

    await executeCleaningSteps([step], note.trim() || undefined);
    setNote("");
  }

  function renderSuggestionActions(w: ProfileWarning) {
    const colInfo = w.column ? columnMap.get(w.column) : undefined;
    const isNumeric = colInfo?.effectiveType === "numeric";

    if (w.code === "duplicate_rows") {
      return (
        <Button
          size="xs"
          disabled={Boolean(busyMessage)}
          onClick={() =>
            executeCleaningSteps(
              [{ action: "drop_duplicates" }],
              "Loại bỏ dòng trùng",
            )
          }
        >
          Xóa {w.count ?? ""} dòng trùng
        </Button>
      );
    }

    if (w.code === "high_missing" && w.column) {
      const col = w.column;
      return (
        <div className="flex flex-wrap gap-1.5">
          {isNumeric ? (
            <>
              <Button
                size="xs"
                disabled={Boolean(busyMessage)}
                onClick={() =>
                  executeCleaningSteps([
                    { action: "fill_missing", column: col, strategy: "median" },
                  ])
                }
              >
                Điền Trung vị
              </Button>
              <Button
                variant="outline"
                size="xs"
                disabled={Boolean(busyMessage)}
                onClick={() =>
                  executeCleaningSteps([
                    { action: "fill_missing", column: col, strategy: "mean" },
                  ])
                }
              >
                Điền Trung bình
              </Button>
            </>
          ) : (
            <Button
              size="xs"
              disabled={Boolean(busyMessage)}
              onClick={() =>
                executeCleaningSteps([
                  { action: "fill_missing", column: col, strategy: "mode" },
                ])
              }
            >
              Điền phổ biến nhất (Mode)
            </Button>
          )}
          <Button
            variant="outline"
            size="xs"
            disabled={Boolean(busyMessage)}
            onClick={() =>
              executeCleaningSteps([
                { action: "fill_missing", column: col, strategy: "drop_rows" },
              ])
            }
          >
            Xóa dòng thiếu
          </Button>
          <Button
            variant="ghost"
            size="xs"
            disabled={Boolean(busyMessage)}
            onClick={() =>
              executeCleaningSteps([{ action: "drop_columns", columns: [col] }])
            }
          >
            Bỏ cột
          </Button>
        </div>
      );
    }

    if (w.code === "outliers_detected" && w.column) {
      const col = w.column;
      return (
        <div className="flex flex-wrap gap-1.5">
          <Button
            size="xs"
            disabled={Boolean(busyMessage)}
            onClick={() =>
              executeCleaningSteps([
                { action: "handle_outliers", column: col, strategy: "clip_iqr" },
              ])
            }
          >
            Kẹp biên IQR (Clip)
          </Button>
          <Button
            variant="outline"
            size="xs"
            disabled={Boolean(busyMessage)}
            onClick={() =>
              executeCleaningSteps([
                {
                  action: "handle_outliers",
                  column: col,
                  strategy: "remove_iqr",
                },
              ])
            }
          >
            Xóa dòng ngoại lệ
          </Button>
        </div>
      );
    }

    if (w.code === "constant_column" && w.column) {
      const col = w.column;
      return (
        <Button
          variant="outline"
          size="xs"
          disabled={Boolean(busyMessage)}
          onClick={() =>
            executeCleaningSteps([{ action: "drop_columns", columns: [col] }])
          }
        >
          Loại bỏ cột hằng số
        </Button>
      );
    }

    return null;
  }

  const actionableWarnings =
    profile?.warnings.filter((w) => w.code !== "suspected_id") ?? [];
  const needsColumn = action !== "drop_duplicates";

  return (
    <div className="space-y-6">
      {busyMessage && (
        <Alert>
          <Loader2 className="size-4 animate-spin" />
          <AlertDescription>{busyMessage}</AlertDescription>
        </Alert>
      )}

      {error && (
        <Alert variant="destructive">
          <AlertCircle className="size-4" />
          <AlertTitle>Thao tác thất bại</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {/* 0. D3 CANVAS MISSING MATRIX */}
      {missingMatrix && <ChartRenderer payload={missingMatrix} />}

      {/* 1. GUIDED SUGGESTIONS */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Sparkles className="size-4" />
            Gợi ý làm sạch có hướng dẫn ({actionableWarnings.length})
          </CardTitle>
          <CardDescription>
            Mỗi thao tác tạo ra một phiên bản Parquet mới — bạn luôn có thể hoàn
            tác về bản gốc bất cứ lúc nào.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {actionableWarnings.length === 0 ? (
            <div className="flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-300">
              <CheckCircle2 className="size-4 shrink-0" />
              Phiên bản dữ liệu hiện tại đã sạch các cảnh báo thiếu dữ liệu nặng,
              dòng trùng và giá trị ngoại lệ!
            </div>
          ) : (
            <div className="space-y-2.5">
              {actionableWarnings.map((w, idx) => (
                <div
                  key={`${w.code}-${w.column ?? idx}`}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-muted/25 p-3"
                >
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-2 text-xs font-medium">
                      <Badge variant="outline" className="uppercase">
                        {w.code}
                      </Badge>
                      {w.column && (
                        <span className="font-semibold">{w.column}</span>
                      )}
                    </div>
                    <p className="text-xs text-muted-foreground">{w.message}</p>
                  </div>
                  {renderSuggestionActions(w)}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* 2. CUSTOM STEP BUILDER */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Wrench className="size-4" />
            Tự tạo bước làm sạch tùy chỉnh
          </CardTitle>
          <CardDescription>
            Áp dụng chuẩn hóa chuỗi, ép kiểu ngày/số, điền hằng số hoặc loại bỏ
            cột theo ý muốn.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={handleCustomSubmit}
            className="grid gap-4 md:grid-cols-4"
          >
            <div className="space-y-1.5">
              <Label>Thao tác</Label>
              <Select
                value={action}
                onValueChange={(v) => {
                  if (v) setAction(v as CleaningActionType);
                }}
              >
                <SelectTrigger className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {ACTION_OPTIONS.map((opt) => (
                    <SelectItem key={opt.value} value={opt.value}>
                      {opt.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {needsColumn && (
              <div className="space-y-1.5">
                <Label>Cột áp dụng</Label>
                <Select
                  value={effectiveTargetCol}
                  onValueChange={(v) => {
                    if (v) setTargetCol(v);
                  }}
                >
                  <SelectTrigger className="w-full">
                    <SelectValue placeholder="Chọn cột" />
                  </SelectTrigger>
                  <SelectContent>
                    {columns.map((c) => (
                      <SelectItem key={c.id} value={c.name}>
                        {c.name} ({c.effectiveType})
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            )}

            {strategies.length > 0 && (
              <div className="space-y-1.5">
                <Label>Phương pháp</Label>
                <Select
                  value={effectiveStrategy}
                  onValueChange={(v) => {
                    if (v) setStrategy(v as CleaningStrategy);
                  }}
                >
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {strategies.map((s) => (
                      <SelectItem key={s.value} value={s.value}>
                        {s.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            )}

            {action === "fill_missing" && effectiveStrategy === "constant" && (
              <div className="space-y-1.5">
                <Label htmlFor="const-val">Giá trị điền</Label>
                <Input
                  id="const-val"
                  required
                  value={constantValue}
                  onChange={(e) => setConstantValue(e.target.value)}
                  placeholder="VD: Không có ghi chú / 0"
                />
              </div>
            )}

            <div className="space-y-1.5">
              <Label htmlFor="clean-note">Ghi chú bước (tùy chọn)</Label>
              <Input
                id="clean-note"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="VD: Chuẩn hóa dữ liệu trước thống kê"
              />
            </div>

            <div className="flex items-end md:col-span-4">
              <Button type="submit" disabled={Boolean(busyMessage)}>
                Áp dụng & Tạo Version mới
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* 3. VERSION LINEAGE & ROLLBACK */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <History className="size-4" />
            Lịch sử Phiên bản & Hoàn tác ({versions.length})
          </CardTitle>
          <CardDescription>
            Mỗi bước được ghi nhận đầy đủ để tái lập nghiên cứu hoặc quay lại dữ
            liệu trước đó chỉ với 1 click.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {loadingVersions ? (
            <p className="text-xs text-muted-foreground">
              Đang tải lịch sử phiên bản...
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Phiên bản</TableHead>
                  <TableHead>Mô tả bước xử lý</TableHead>
                  <TableHead>Kích thước</TableHead>
                  <TableHead>Thời điểm tạo</TableHead>
                  <TableHead className="text-right">Hành động</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {versions.map((v) => (
                  <TableRow key={v.id}>
                    <TableCell className="font-medium whitespace-nowrap">
                      <div className="flex items-center gap-2">
                        <span>v{v.versionNumber}</span>
                        {v.isCurrent && (
                          <Badge
                            variant="outline"
                            className="border-emerald-500/40 bg-emerald-500/10 text-emerald-400"
                          >
                            Đang dùng
                          </Badge>
                        )}
                      </div>
                    </TableCell>
                    <TableCell className="max-w-md text-xs">
                      {describeVersionOrigin(v)}
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-xs text-muted-foreground">
                      {v.rows !== null && v.cols !== null
                        ? `${v.rows.toLocaleString()} dòng × ${v.cols} cột`
                        : "—"}
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-xs text-muted-foreground">
                      {new Date(v.createdAt).toLocaleString("vi-VN")}
                    </TableCell>
                    <TableCell className="text-right">
                      {!v.isCurrent && (
                        <Button
                          variant="outline"
                          size="xs"
                          disabled={Boolean(busyMessage)}
                          onClick={() =>
                            handleActivateVersion(v.id, v.versionNumber)
                          }
                        >
                          <RotateCcw className="size-3" />
                          Khôi phục bản này
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
