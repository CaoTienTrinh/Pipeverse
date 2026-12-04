"use client";

import type {
  ComponentHealthStatus,
  HealthCheckResponse,
} from "@pipeverse/contracts";
import {
  Activity,
  AlertCircle,
  ArrowRight,
  FileSpreadsheet,
  Globe,
  Loader2,
  RefreshCw,
  Sparkles,
  Upload,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ChangeEvent,
  FormEvent,
  useCallback,
  useEffect,
  useState,
} from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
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
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAuth } from "@/context/auth-context";
import { CatalogBrowser } from "@/features/catalog/CatalogBrowser";
import { api, type DatasetSummary } from "@/lib/api";

const SAMPLE_CAFE_CSV = [
  "order_id,customer_id,order_time,product,revenue_vnd,discount_pct,rating,city,note",
  "ORD-001,CUS-01,2026-06-01 08:15:00,Ca phe sua,45000,0,5,Ho Chi Minh,",
  "ORD-002,CUS-02,2026-06-01 09:00:00,Tra dao,55000,5,4,Ha Noi,Khach quen",
  "ORD-003,CUS-03,2026-06-02 10:30:00,Matcha,65000,0,5,Ho Chi Minh,",
  "ORD-004,CUS-01,2026-06-10 09:15:00,Ca phe sua,48000,0,5,Ho Chi Minh,",
  "ORD-005,CUS-04,2026-06-12 11:00:00,Bac xiu,50000,10,3,Da Nang,",
  "ORD-006,CUS-02,2026-06-18 09:20:00,Tra dao,58000,0,4,Ha Noi,",
  "ORD-007,CUS-01,2026-06-24 08:45:00,Ca phe sua,52000,0,5,Ho Chi Minh,",
  "ORD-008,CUS-02,2026-06-25 17:10:00,Matcha,990000,15,2,Ha Noi,Don tiec cong ty",
  "ORD-008,CUS-02,2026-06-25 17:10:00,Matcha,990000,15,2,Ha Noi,Don tiec cong ty",
].join("\n");

function HealthBadge({ status }: { status: ComponentHealthStatus }) {
  if (status === "ok") {
    return (
      <Badge
        variant="outline"
        className="border-emerald-500/40 bg-emerald-500/10 text-emerald-400"
      >
        OK
      </Badge>
    );
  }
  if (status === "degraded") {
    return (
      <Badge
        variant="outline"
        className="border-amber-500/40 bg-amber-500/10 text-amber-400"
      >
        DEGRADED
      </Badge>
    );
  }
  return <Badge variant="destructive">ERROR</Badge>;
}

function DatasetStatusBadge({ status }: { status: DatasetSummary["status"] }) {
  if (status === "READY") {
    return (
      <Badge
        variant="outline"
        className="border-emerald-500/40 bg-emerald-500/10 text-emerald-400"
      >
        READY
      </Badge>
    );
  }
  if (status === "FAILED") {
    return <Badge variant="destructive">FAILED</Badge>;
  }
  return <Badge variant="secondary">{status}</Badge>;
}

function formatBytes(bytes: number | null): string {
  if (bytes === null || bytes === undefined) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function HomePage() {
  const router = useRouter();
  const { user, workspaces } = useAuth();
  const activeWorkspaceId = workspaces[0]?.id;

  const [health, setHealth] = useState<HealthCheckResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [loadingDatasets, setLoadingDatasets] = useState(false);

  // File upload state
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [datasetName, setDatasetName] = useState("");
  const [sheetName, setSheetName] = useState("");
  const [fileRecordsPath, setFileRecordsPath] = useState("");

  // API import state
  const [apiDatasetName, setApiDatasetName] = useState("");
  const [apiUrl, setApiUrl] = useState("");
  const [apiBearerToken, setApiBearerToken] = useState("");
  const [apiRecordsPath, setApiRecordsPath] = useState("");

  const [uploadStep, setUploadStep] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const fetchHealth = useCallback(async () => {
    try {
      setHealthError(null);
      const res = await api.getReadiness();
      setHealth(res);
    } catch (err) {
      setHealthError(
        err instanceof Error ? err.message : "Không gọi được NestJS API",
      );
    }
  }, []);

  const fetchDatasets = useCallback(async () => {
    if (!user) {
      setDatasets([]);
      return;
    }
    setLoadingDatasets(true);
    try {
      const res = await api.listDatasets(activeWorkspaceId);
      setDatasets(res.datasets);
    } catch {
      // ignore transient fetch errors
    } finally {
      setLoadingDatasets(false);
    }
  }, [user, activeWorkspaceId]);

  useEffect(() => {
    let cancelled = false;
    Promise.resolve().then(() => {
      if (!cancelled) void fetchHealth();
    });
    return () => {
      cancelled = true;
    };
  }, [fetchHealth]);

  useEffect(() => {
    let cancelled = false;
    Promise.resolve().then(() => {
      if (!cancelled) void fetchDatasets();
    });
    return () => {
      cancelled = true;
    };
  }, [fetchDatasets]);

  async function pollJobUntilDone(jobId: string, datasetId: string) {
    for (let i = 0; i < 35; i++) {
      await new Promise((r) => setTimeout(r, 800));
      const job = await api.getJob(jobId);
      if (job.status === "COMPLETED") {
        setUploadStep(null);
        router.push(`/datasets/${datasetId}`);
        return;
      }
      if (job.status === "FAILED") {
        throw new Error(job.error || "Xử lý dữ liệu thất bại");
      }
    }
    setUploadStep(null);
    router.push(`/datasets/${datasetId}`);
  }

  async function runUploadFlow(
    file: File,
    name: string,
    opts?: { sheetName?: string; recordsPath?: string },
  ) {
    setUploadError(null);
    setUploadStep("1/3 • Tạo bản ghi dataset & xin Presigned URL...");
    try {
      const created = await api.createDataset({
        name:
          name.trim() ||
          file.name.replace(/\.(csv|tsv|xlsx|json|jsonl|ndjson|parquet)$/i, ""),
        filename: file.name,
        contentType: file.type || "application/octet-stream",
        sheetName: opts?.sheetName?.trim() || undefined,
        recordsPath: opts?.recordsPath?.trim() || undefined,
        workspaceId: activeWorkspaceId,
      });

      setUploadStep(
        `2/3 • Đẩy file gốc lên Object Storage (${created.storageDriver.toUpperCase()})...`,
      );
      await api.uploadToPresignedUrl(created.uploadUrl, file);

      setUploadStep(
        "3/3 • Python đang chuẩn hóa về Parquet & phân loại 3 tầng...",
      );
      const { jobId } = await api.completeDatasetUpload(created.dataset.id);
      await pollJobUntilDone(jobId, created.dataset.id);
    } catch (err) {
      setUploadStep(null);
      setUploadError(err instanceof Error ? err.message : "Upload thất bại");
    }
  }

  function handleFileChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0] ?? null;
    setSelectedFile(file);
    setUploadError(null);
    if (file && !datasetName) {
      setDatasetName(
        file.name.replace(/\.(csv|tsv|xlsx|json|jsonl|ndjson|parquet)$/i, ""),
      );
    }
  }

  async function handleFormSubmit(e: FormEvent) {
    e.preventDefault();
    if (!selectedFile) return;
    await runUploadFlow(selectedFile, datasetName, {
      sheetName,
      recordsPath: fileRecordsPath,
    });
  }

  async function handleApiImportSubmit(e: FormEvent) {
    e.preventDefault();
    setUploadError(null);
    setUploadStep(
      "Đang kết nối REST API (chống SSRF) → Chuẩn hóa Parquet & Phân loại 3 tầng...",
    );
    try {
      const res = await api.importApiDataset({
        name: apiDatasetName.trim(),
        url: apiUrl.trim(),
        method: "GET",
        bearerToken: apiBearerToken.trim() || undefined,
        recordsPath: apiRecordsPath.trim() || undefined,
        workspaceId: activeWorkspaceId,
      });
      await pollJobUntilDone(res.jobId, res.datasetId);
    } catch (err) {
      setUploadStep(null);
      setUploadError(err instanceof Error ? err.message : "Kéo API thất bại");
    }
  }

  async function handleQuickSampleUpload() {
    const sampleFile = new File([SAMPLE_CAFE_CSV], "cafe_business_sample.csv", {
      type: "text/csv",
    });
    await runUploadFlow(sampleFile, "Doanh thu & Khách hàng Quán Cà Phê (Mẫu)");
  }

  const extLower = selectedFile?.name.toLowerCase() ?? "";
  const isExcel = extLower.endsWith(".xlsx");
  const isJson = extLower.endsWith(".json");

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Data Catalog, Nạp Đa nguồn & Unified Tool Layer
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Khám phá 5 bộ dữ liệu chuẩn có bản quyền & từ điển cột • Nạp CSV,
            Excel, JSON, Parquet, REST API • Phân tích thống kê & B2B/MCP Tools.
          </p>
        </div>
        <Link
          href="/developer"
          className={buttonVariants({ variant: "outline", size: "sm" })}
        >
          API Keys & 19 Unified Tools →
        </Link>
      </div>

      {/* Data Catalog v1 */}
      <CatalogBrowser
        isAuthenticated={Boolean(user)}
        onImported={() => void fetchDatasets()}
      />

      {/* Multi-Source Ingest Card */}
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2 text-base">
              <Upload className="size-4" />
              Nhập dữ liệu mới (File hoặc REST API)
            </CardTitle>
            <CardDescription>
              Mọi nguồn đầu vào đều được chuyển thẳng sang Parquet nén `zstd` ở
              Python worker.
            </CardDescription>
          </div>
          {user && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={Boolean(uploadStep)}
              onClick={handleQuickSampleUpload}
            >
              <Sparkles className="size-3.5" />
              Dùng thử Dataset Kinh doanh mẫu (1 click)
            </Button>
          )}
        </CardHeader>
        <CardContent className="space-y-4">
          {!user ? (
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-border bg-muted/40 p-4">
              <p className="text-sm text-muted-foreground">
                Bạn cần đăng nhập hoặc tạo tài khoản trước khi nạp dữ liệu vào
                workspace.
              </p>
              <div className="flex gap-2">
                <Link
                  href="/login"
                  className={buttonVariants({ variant: "outline", size: "sm" })}
                >
                  Đăng nhập
                </Link>
                <Link
                  href="/register"
                  className={buttonVariants({ variant: "default", size: "sm" })}
                >
                  Tạo tài khoản
                </Link>
              </div>
            </div>
          ) : (
            <Tabs defaultValue="file" className="space-y-4">
              <TabsList>
                <TabsTrigger value="file">
                  <FileSpreadsheet className="size-3.5" />
                  Upload File (CSV, Excel, JSON, Parquet)
                </TabsTrigger>
                <TabsTrigger value="api">
                  <Globe className="size-3.5" />
                  Kết nối REST API (Doanh nghiệp)
                </TabsTrigger>
              </TabsList>

              <TabsContent value="file">
                <form
                  onSubmit={handleFormSubmit}
                  className="grid gap-4 md:grid-cols-3"
                >
                  <div className="space-y-2">
                    <Label htmlFor="data-file">
                      Chọn file (.csv, .tsv, .xlsx, .json, .jsonl, .parquet)
                    </Label>
                    <Input
                      id="data-file"
                      type="file"
                      accept=".csv,.tsv,.xlsx,.json,.jsonl,.ndjson,.parquet"
                      required
                      onChange={handleFileChange}
                    />
                  </div>

                  <div className="space-y-2">
                    <Label htmlFor="dataset-name">Tên hiển thị Dataset</Label>
                    <Input
                      id="dataset-name"
                      type="text"
                      required
                      value={datasetName}
                      onChange={(e) => setDatasetName(e.target.value)}
                      placeholder="VD: Đơn hàng quý 3"
                    />
                  </div>

                  {isExcel && (
                    <div className="space-y-2">
                      <Label htmlFor="sheet-name">
                        Tên Sheet Excel (tùy chọn)
                      </Label>
                      <Input
                        id="sheet-name"
                        type="text"
                        value={sheetName}
                        onChange={(e) => setSheetName(e.target.value)}
                        placeholder="Trống = sheet đầu không rỗng"
                      />
                    </div>
                  )}

                  {isJson && (
                    <div className="space-y-2">
                      <Label htmlFor="json-path">
                        JSON Path tới mảng dữ liệu (tùy chọn)
                      </Label>
                      <Input
                        id="json-path"
                        type="text"
                        value={fileRecordsPath}
                        onChange={(e) => setFileRecordsPath(e.target.value)}
                        placeholder="VD: data.orders (trống = tự dò)"
                      />
                    </div>
                  )}

                  <div className="flex items-end">
                    <Button
                      type="submit"
                      disabled={!selectedFile || Boolean(uploadStep)}
                      className="w-full"
                    >
                      {uploadStep ? (
                        <>
                          <Loader2 className="size-4 animate-spin" />
                          Đang xử lý...
                        </>
                      ) : (
                        <>
                          <Upload className="size-4" />
                          Upload & Phân tích
                        </>
                      )}
                    </Button>
                  </div>
                </form>
              </TabsContent>

              <TabsContent value="api">
                <form
                  onSubmit={handleApiImportSubmit}
                  className="grid gap-4 md:grid-cols-2"
                >
                  <div className="space-y-2">
                    <Label htmlFor="api-ds-name">Tên Dataset</Label>
                    <Input
                      id="api-ds-name"
                      required
                      value={apiDatasetName}
                      onChange={(e) => setApiDatasetName(e.target.value)}
                      placeholder="VD: Danh mục sản phẩm từ ERP/POS"
                    />
                  </div>

                  <div className="space-y-2">
                    <Label htmlFor="api-url">REST API Endpoint (JSON)</Label>
                    <Input
                      id="api-url"
                      type="url"
                      required
                      value={apiUrl}
                      onChange={(e) => setApiUrl(e.target.value)}
                      placeholder="https://dummyjson.com/products"
                    />
                  </div>

                  <div className="space-y-2">
                    <Label htmlFor="api-records-path">
                      JSON Path tới danh sách bản ghi (tùy chọn)
                    </Label>
                    <Input
                      id="api-records-path"
                      value={apiRecordsPath}
                      onChange={(e) => setApiRecordsPath(e.target.value)}
                      placeholder="VD: products hoặc data.items (trống = tự dò)"
                    />
                  </div>

                  <div className="space-y-2">
                    <Label htmlFor="api-token">
                      Bearer Token xác thực (tùy chọn — không lưu vào DB)
                    </Label>
                    <Input
                      id="api-token"
                      type="password"
                      value={apiBearerToken}
                      onChange={(e) => setApiBearerToken(e.target.value)}
                      placeholder="eyJhbGci..."
                    />
                  </div>

                  <div className="md:col-span-2">
                    <Button
                      type="submit"
                      disabled={!apiUrl || !apiDatasetName || Boolean(uploadStep)}
                    >
                      <Globe className="size-4" />
                      Kéo API & Chuẩn hóa Parquet
                    </Button>
                  </div>
                </form>
              </TabsContent>
            </Tabs>
          )}

          {uploadStep && (
            <Alert>
              <Loader2 className="size-4 animate-spin" />
              <AlertDescription>{uploadStep}</AlertDescription>
            </Alert>
          )}

          {uploadError && (
            <Alert variant="destructive">
              <AlertCircle className="size-4" />
              <AlertDescription>{uploadError}</AlertDescription>
            </Alert>
          )}
        </CardContent>
      </Card>

      {/* Datasets List */}
      {user && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <FileSpreadsheet className="size-4" />
                Datasets của bạn ({datasets.length})
              </CardTitle>
              <CardDescription>
                Danh sách các bộ dữ liệu đã chuẩn hóa về Parquet trong workspace.
              </CardDescription>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={fetchDatasets}
              disabled={loadingDatasets}
            >
              <RefreshCw
                className={`size-3.5 ${loadingDatasets ? "animate-spin" : ""}`}
              />
              Làm mới
            </Button>
          </CardHeader>
          <CardContent>
            {datasets.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                Chưa có dataset nào. Bấm nút{" "}
                <span className="font-medium text-foreground">
                  &ldquo;Dùng thử Dataset Kinh doanh mẫu (1 click)&rdquo;
                </span>{" "}
                ở trên để trải nghiệm ngay.
              </p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Tên Dataset</TableHead>
                    <TableHead>Nguồn</TableHead>
                    <TableHead>Trạng thái</TableHead>
                    <TableHead>Dòng × Cột</TableHead>
                    <TableHead>Dung lượng</TableHead>
                    <TableHead>Domain gợi ý</TableHead>
                    <TableHead className="text-right">Chi tiết</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {datasets.map((ds) => (
                    <TableRow key={ds.id}>
                      <TableCell className="font-medium">{ds.name}</TableCell>
                      <TableCell>
                        <Badge variant="outline" className="text-[10px]">
                          {ds.source}
                        </Badge>
                      </TableCell>
                      <TableCell>
                        <DatasetStatusBadge status={ds.status} />
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {ds.rows !== null && ds.cols !== null
                          ? `${ds.rows.toLocaleString()} × ${ds.cols}`
                          : "—"}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {formatBytes(ds.sizeBytes)}
                      </TableCell>
                      <TableCell className="capitalize text-muted-foreground">
                        {ds.domainPack ?? "—"}
                      </TableCell>
                      <TableCell className="text-right">
                        <Link
                          href={`/datasets/${ds.id}`}
                          className={buttonVariants({
                            variant: "ghost",
                            size: "xs",
                          })}
                        >
                          Xem & Phân tích
                          <ArrowRight className="size-3" />
                        </Link>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      )}

      {/* System Readiness */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div className="flex items-center gap-2">
            <Activity className="size-4 text-muted-foreground" />
            <CardTitle className="text-sm">
              Trạng thái kết nối hạ tầng (/health/ready)
            </CardTitle>
          </div>
          <div className="flex items-center gap-2">
            {health && <HealthBadge status={health.status} />}
            <Button variant="outline" size="xs" onClick={fetchHealth}>
              <RefreshCw className="size-3" />
              Kiểm tra lại
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {healthError && (
            <Alert variant="destructive">
              <AlertCircle className="size-4" />
              <AlertDescription>
                Chưa kết nối được NestJS (http://localhost:4000): {healthError}
              </AlertDescription>
            </Alert>
          )}

          {health && (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {Object.entries(health.checks).map(([name, check]) => (
                <div
                  key={name}
                  className="rounded-lg border border-border bg-muted/30 p-3"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium capitalize">
                      {name.replace("_", " ")}
                    </span>
                    <HealthBadge status={check.status} />
                  </div>
                  <div className="mt-1.5 text-[11px] text-muted-foreground">
                    {check.latency_ms != null ? `${check.latency_ms} ms` : "—"}
                    {check.detail ? ` • ${check.detail}` : ""}
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
