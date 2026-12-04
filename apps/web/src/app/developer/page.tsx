"use client";

import type {
  ApiKeyItem,
  ToolAuditLogItem,
  ToolDescriptor,
  ToolExportFormat,
} from "@pipeverse/contracts";
import {
  Check,
  Code2,
  Copy,
  KeyRound,
  Loader2,
  Plus,
  RefreshCw,
  ShieldAlert,
  Terminal,
  Trash2,
} from "lucide-react";
import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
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
import { api } from "@/lib/api";

const API_BASE = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:4000"
).replace(/\/+$/, "");

export default function DeveloperHubPage() {
  const { user, workspaces } = useAuth();
  const activeWorkspaceId = workspaces[0]?.id;

  const [tools, setTools] = useState<ToolDescriptor[]>([]);
  const [selectedTool, setSelectedTool] = useState<string>("compare_groups");
  const [exportFormat, setExportFormat] = useState<ToolExportFormat>("raw");
  const [exportedSchemaJson, setExportedSchemaJson] = useState<string>("");

  const [apiKeys, setApiKeys] = useState<ApiKeyItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<ToolAuditLogItem[]>([]);
  const [loadingAuthData, setLoadingAuthData] = useState(false);

  const [newKeyName, setNewKeyName] = useState("B2B Production Integration");
  const [newRateLimit, setNewRateLimit] = useState("120");
  const [creatingKey, setCreatingKey] = useState(false);
  const [justCreatedRawKey, setJustCreatedRawKey] = useState<string | null>(
    null,
  );
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadToolsAndExport = useCallback(async (fmt: ToolExportFormat) => {
    try {
      const [rawList, formatted] = await Promise.all([
        api.listTools("raw"),
        api.exportToolDefinitions(fmt),
      ]);
      setTools(rawList.tools);
      setExportedSchemaJson(JSON.stringify(formatted, null, 2));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Không tải được danh mục Tool",
      );
    }
  }, []);

  const loadWorkspaceSecurity = useCallback(async () => {
    if (!user) return;
    setLoadingAuthData(true);
    try {
      const [keysRes, logsRes] = await Promise.all([
        api.listApiKeys(activeWorkspaceId),
        api.listToolAuditLogs(25),
      ]);
      setApiKeys(keysRes.apiKeys);
      setAuditLogs(logsRes.logs);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Không tải được API Keys / Audit Logs",
      );
    } finally {
      setLoadingAuthData(false);
    }
  }, [user, activeWorkspaceId]);

  useEffect(() => {
    let cancelled = false;
    Promise.resolve().then(() => {
      if (!cancelled) void loadToolsAndExport(exportFormat);
    });
    return () => {
      cancelled = true;
    };
  }, [loadToolsAndExport, exportFormat]);

  useEffect(() => {
    let cancelled = false;
    Promise.resolve().then(() => {
      if (!cancelled) void loadWorkspaceSecurity();
    });
    return () => {
      cancelled = true;
    };
  }, [loadWorkspaceSecurity]);

  async function handleCreateKey(e: FormEvent) {
    e.preventDefault();
    if (!newKeyName.trim()) return;
    setCreatingKey(true);
    setError(null);
    try {
      const res = await api.createApiKey({
        name: newKeyName.trim(),
        rateLimitPerMin: Math.max(5, Math.min(1200, Number(newRateLimit) || 60)),
        workspaceId: activeWorkspaceId,
      });
      setJustCreatedRawKey(res.rawKey);
      await loadWorkspaceSecurity();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tạo API Key thất bại");
    } finally {
      setCreatingKey(false);
    }
  }

  async function handleRevokeKey(id: string) {
    try {
      await api.revokeApiKey(id);
      await loadWorkspaceSecurity();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Thu hồi khóa thất bại");
    }
  }

  function copyText(id: string, text: string) {
    void navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1800);
  }

  const activeTool =
    tools.find((t) => t.name === selectedTool) ?? tools[0] ?? null;

  const sampleCurl = `curl -X POST "${API_BASE}/v1/tools/${activeTool?.name ?? "compare_groups"}/invoke?mode=full" \\
  -H "X-API-Key: ${justCreatedRawKey ?? "pv_live_YOUR_WORKSPACE_API_KEY"}" \\
  -H "Content-Type: application/json" \\
  -d '{
    "datasetVersionId": "PINNED_DATASET_VERSION_ID",
    "valueColumn": "grdp_per_capita_million_vnd",
    "groupColumn": "region",
    "test": "auto"
  }'`;

  const sampleMcpConfig = JSON.stringify(
    {
      mcpServers: {
        pipeverse: {
          type: "http",
          url: `${API_BASE}/v1/mcp`,
          headers: {
            "X-API-Key": justCreatedRawKey ?? "pv_live_YOUR_WORKSPACE_API_KEY",
          },
        },
      },
    },
    null,
    2,
  );

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight">
            <Code2 className="size-6 text-primary" />
            Unified Tool Layer — B2B REST API & MCP Agent Hub
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Định nghĩa 1 lần — 3 nơi gọi chung: Giao diện Web, AI nội bộ và đối
            tác B2B bên ngoài qua REST (
            <code className="font-mono text-xs">full</code>) hoặc MCP Streamable
            HTTP (<code className="font-mono text-xs">compact</code>).
          </p>
        </div>
      </div>

      {error && (
        <Alert variant="destructive">
          <ShieldAlert className="size-4" />
          <AlertDescription className="text-xs">{error}</AlertDescription>
        </Alert>
      )}

      {/* SECTION 1: API KEYS */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <KeyRound className="size-4 text-primary" />
            Workspace API Keys (pv_live_...)
          </CardTitle>
          <CardDescription>
            Khóa xác thực cho hệ thống B2B hoặc AI Agent bên ngoài. Khóa gốc chỉ
            hiển thị một lần duy nhất lúc khởi tạo; cơ sở dữ liệu chỉ lưu mã băm
            SHA-256.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {!user ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-muted/30 p-4">
              <p className="text-xs text-muted-foreground">
                Đăng nhập vào Workspace để tạo API Key và xem nhật ký Audit Log.
                Bạn vẫn có thể duyệt toàn bộ 19 JSON Schema bên dưới.
              </p>
              <Link
                href="/login"
                className={buttonVariants({ variant: "default", size: "sm" })}
              >
                Đăng nhập
              </Link>
            </div>
          ) : (
            <>
              <form
                onSubmit={handleCreateKey}
                className="grid gap-3 sm:grid-cols-4"
              >
                <div className="space-y-1.5 sm:col-span-2">
                  <Label className="text-xs">Tên định danh khóa</Label>
                  <Input
                    value={newKeyName}
                    onChange={(e) => setNewKeyName(e.target.value)}
                    placeholder="VD: BI Pipeline / Claude MCP Agent"
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label className="text-xs">Giới hạn (requests/phút)</Label>
                  <Input
                    type="number"
                    min={5}
                    max={1200}
                    value={newRateLimit}
                    onChange={(e) => setNewRateLimit(e.target.value)}
                  />
                </div>
                <div className="flex items-end">
                  <Button
                    type="submit"
                    className="w-full"
                    disabled={creatingKey}
                  >
                    {creatingKey ? (
                      <Loader2 className="size-4 animate-spin" />
                    ) : (
                      <Plus className="size-4" />
                    )}
                    Tạo API Key mới
                  </Button>
                </div>
              </form>

              {justCreatedRawKey && (
                <Alert className="border-emerald-500/40 bg-emerald-500/10">
                  <AlertTitle className="text-xs font-semibold text-emerald-400">
                    Sao chép khóa ngay bây giờ (chỉ hiển thị 1 lần duy nhất)
                  </AlertTitle>
                  <AlertDescription className="mt-2 flex flex-wrap items-center justify-between gap-2">
                    <code className="rounded bg-background px-2.5 py-1 font-mono text-xs text-foreground">
                      {justCreatedRawKey}
                    </code>
                    <Button
                      type="button"
                      size="xs"
                      variant="secondary"
                      onClick={() => copyText("raw-key", justCreatedRawKey)}
                    >
                      {copiedId === "raw-key" ? (
                        <>
                          <Check className="size-3" />
                          Đã chép
                        </>
                      ) : (
                        <>
                          <Copy className="size-3" />
                          Sao chép khóa
                        </>
                      )}
                    </Button>
                  </AlertDescription>
                </Alert>
              )}

              {apiKeys.length > 0 && (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Tên khóa</TableHead>
                      <TableHead>Prefix</TableHead>
                      <TableHead>Scopes</TableHead>
                      <TableHead>Quota/phút</TableHead>
                      <TableHead>Lần gọi gần nhất</TableHead>
                      <TableHead>Trạng thái</TableHead>
                      <TableHead className="text-right">Thao tác</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {apiKeys.map((k) => (
                      <TableRow key={k.id}>
                        <TableCell className="font-medium">{k.name}</TableCell>
                        <TableCell className="font-mono text-xs">
                          {k.keyPrefix}...
                        </TableCell>
                        <TableCell className="font-mono text-[11px] text-muted-foreground">
                          {k.scopes.join(", ")}
                        </TableCell>
                        <TableCell className="text-xs">
                          {k.rateLimitPerMin}/min
                        </TableCell>
                        <TableCell className="text-xs text-muted-foreground">
                          {k.lastUsedAt
                            ? new Date(k.lastUsedAt).toLocaleString("vi-VN")
                            : "Chưa dùng"}
                        </TableCell>
                        <TableCell>
                          {k.revokedAt ? (
                            <Badge variant="destructive" className="text-[10px]">
                              Đã thu hồi
                            </Badge>
                          ) : (
                            <Badge
                              variant="outline"
                              className="border-emerald-500/40 bg-emerald-500/10 text-[10px] text-emerald-400"
                            >
                              Đang hoạt động
                            </Badge>
                          )}
                        </TableCell>
                        <TableCell className="text-right">
                          {!k.revokedAt && (
                            <Button
                              type="button"
                              variant="ghost"
                              size="xs"
                              onClick={() => void handleRevokeKey(k.id)}
                            >
                              <Trash2 className="size-3.5 text-destructive" />
                              Thu hồi
                            </Button>
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </>
          )}
        </CardContent>
      </Card>

      {/* SECTION 2: 19 UNIFIED TOOLS & EXPORT SCHEMAS */}
      <Tabs defaultValue="catalog" className="space-y-4">
        <TabsList>
          <TabsTrigger value="catalog">
            Danh mục {tools.length} Tools
          </TabsTrigger>
          <TabsTrigger value="integration">
             Tích hợp REST & MCP Config
          </TabsTrigger>
          {user && (
            <TabsTrigger value="audit">
              Tool Audit Log ({auditLogs.length})
            </TabsTrigger>
          )}
        </TabsList>

        <TabsContent value="catalog">
          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-1">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">
                  Danh sách Công cụ ({tools.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="max-h-[520px] space-y-1.5 overflow-auto">
                {tools.map((tool) => (
                  <button
                    key={tool.name}
                    type="button"
                    onClick={() => setSelectedTool(tool.name)}
                    className={`w-full rounded-lg border p-2.5 text-left transition-colors ${
                      activeTool?.name === tool.name
                        ? "border-primary bg-primary/10"
                        : "border-border/60 bg-muted/20 hover:border-border"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <code className="font-mono text-xs font-semibold">
                        {tool.name}
                      </code>
                      <Badge variant="outline" className="text-[10px]">
                        {tool.category}
                      </Badge>
                    </div>
                    <p className="mt-1 line-clamp-2 text-[11px] text-muted-foreground">
                      {tool.title}
                    </p>
                  </button>
                ))}
              </CardContent>
            </Card>

            <Card className="lg:col-span-2">
              {activeTool && (
                <>
                  <CardHeader>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <CardTitle className="font-mono text-base">
                        {activeTool.name}
                      </CardTitle>
                      <div className="flex gap-1.5">
                        <Badge variant="secondary" className="text-[10px]">
                          {activeTool.executionMode}
                        </Badge>
                        <Badge variant="outline" className="text-[10px]">
                          {activeTool.mutatesData
                            ? "Sinh version mới (tools:write)"
                            : "Chỉ đọc (tools:read)"}
                        </Badge>
                      </div>
                    </div>
                    <CardDescription className="text-xs">
                      {activeTool.description}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <div className="text-xs font-medium">
                      Input JSON Schema
                    </div>
                    <pre className="max-h-96 overflow-auto rounded-lg border border-border bg-muted/30 p-3 font-mono text-xs">
                      {JSON.stringify(activeTool.inputSchema, null, 2)}
                    </pre>
                  </CardContent>
                </>
              )}
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="integration" className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader className="flex flex-row items-center justify-between pb-2">
                <div>
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <Terminal className="size-4" />
                    1. B2B System-to-System (REST API)
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Dùng `mode=full` để nhận đủ `ChartPayload` hoặc `mode=compact`
                    để nhận bản rút gọn.
                  </CardDescription>
                </div>
                <Button
                  type="button"
                  size="xs"
                  variant="outline"
                  onClick={() => copyText("curl", sampleCurl)}
                >
                  {copiedId === "curl" ? "Đã chép" : "Copy cURL"}
                </Button>
              </CardHeader>
              <CardContent>
                <pre className="overflow-auto rounded-lg border border-border bg-muted/30 p-3 font-mono text-xs">
                  {sampleCurl}
                </pre>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex flex-row items-center justify-between pb-2">
                <div>
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <Code2 className="size-4" />
                    2. AI Agent / MCP Client (Streamable HTTP)
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Kết nối Claude, Cursor hoặc Agent nội bộ tới `/v1/mcp`
                    (tự động bật `compact` tiết kiệm token).
                  </CardDescription>
                </div>
                <Button
                  type="button"
                  size="xs"
                  variant="outline"
                  onClick={() => copyText("mcp", sampleMcpConfig)}
                >
                  {copiedId === "mcp" ? "Đã chép" : "Copy MCP JSON"}
                </Button>
              </CardHeader>
              <CardContent>
                <pre className="overflow-auto rounded-lg border border-border bg-muted/30 p-3 font-mono text-xs">
                  {sampleMcpConfig}
                </pre>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2 pb-2">
              <div>
                <CardTitle className="text-sm">
                  Xuất toàn bộ Định nghĩa Tool (`GET /v1/tools?format=...`)
                </CardTitle>
              </div>
              <div className="flex gap-1.5">
                {(["raw", "openai", "mcp"] as const).map((fmt) => (
                  <Button
                    key={fmt}
                    type="button"
                    size="xs"
                    variant={exportFormat === fmt ? "default" : "outline"}
                    onClick={() => setExportFormat(fmt)}
                  >
                    {fmt.toUpperCase()}
                  </Button>
                ))}
              </div>
            </CardHeader>
            <CardContent>
              <pre className="max-h-80 overflow-auto rounded-lg border border-border bg-muted/30 p-3 font-mono text-xs">
                {exportedSchemaJson}
              </pre>
            </CardContent>
          </Card>
        </TabsContent>

        {user && (
          <TabsContent value="audit">
            <Card>
              <CardHeader className="flex flex-row items-center justify-between">
                <div>
                  <CardTitle className="text-sm">
                    Nhật ký Gọi Công cụ (Tool Audit Log)
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Ghi nhận mọi lệnh gọi từ Web UI, REST API Key và MCP Agent
                    kèm phiên bản dữ liệu đã ghim.
                  </CardDescription>
                </div>
                <Button
                  type="button"
                  size="xs"
                  variant="outline"
                  disabled={loadingAuthData}
                  onClick={() => void loadWorkspaceSecurity()}
                >
                  <RefreshCw
                    className={`size-3 ${loadingAuthData ? "animate-spin" : ""}`}
                  />
                  Làm mới
                </Button>
              </CardHeader>
              <CardContent>
                {auditLogs.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    Chưa có lệnh gọi tool nào trong Workspace.
                  </p>
                ) : (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Thời gian</TableHead>
                        <TableHead>Tool</TableHead>
                        <TableHead>Nguồn gọi</TableHead>
                        <TableHead>datasetVersionId</TableHead>
                        <TableHead>Trạng thái</TableHead>
                        <TableHead className="text-right">Độ trễ</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {auditLogs.map((log) => (
                        <TableRow key={log.id}>
                          <TableCell className="text-xs text-muted-foreground">
                            {new Date(log.createdAt).toLocaleTimeString("vi-VN")}
                          </TableCell>
                          <TableCell className="font-mono text-xs font-medium">
                            {log.toolName}
                          </TableCell>
                          <TableCell>
                            <Badge variant="outline" className="text-[10px]">
                              {log.callerType}
                              {log.apiKeyPrefix ? ` (${log.apiKeyPrefix})` : ""}
                            </Badge>
                          </TableCell>
                          <TableCell className="font-mono text-[11px] text-muted-foreground">
                            {log.datasetVersionId ?? "—"}
                          </TableCell>
                          <TableCell>
                            <Badge
                              variant={
                                log.status === "ok" ? "secondary" : "destructive"
                              }
                              className="text-[10px]"
                            >
                              {log.status}
                            </Badge>
                          </TableCell>
                          <TableCell className="text-right font-mono text-xs text-muted-foreground">
                            {log.durationMs} ms
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>
          </TabsContent>
        )}
      </Tabs>
    </main>
  );
}
