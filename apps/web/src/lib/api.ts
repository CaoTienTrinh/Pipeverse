import type {
  ApiKeyItem,
  ApiKeyScope,
  BusinessAnalysisReport,
  BusinessColumnMapping,
  CatalogDatasetItem,
  ChartPayload,
  ChartRequest,
  CleanDatasetRequest,
  ColumnProfile,
  ColumnSemanticType,
  ColumnSubType,
  CreateApiKeyResponse,
  DatasetProfile,
  DatasetVersionItem,
  HealthCheckResponse,
  ImportCatalogDatasetResponse,
  ToolAuditLogItem,
  ToolDescriptor,
  ToolExportFormat,
  ToolInvokeResponse,
  ToolResponseMode,
  VisualBoardResponse,
} from "@pipeverse/contracts";

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:4000"
).replace(/\/+$/, "");

const TOKEN_KEY = "pipeverse_access_token";

export interface AuthWorkspace {
  id: string;
  name: string;
  slug: string;
  role: string;
}

export interface AuthUser {
  id: string;
  email: string;
  name: string | null;
}

export interface AuthResponse {
  accessToken: string;
  user: AuthUser;
  workspaces: AuthWorkspace[];
}

export interface DatasetSummary {
  id: string;
  workspaceId: string;
  name: string;
  description: string | null;
  source: string;
  domainPack: string | null;
  status: "UPLOADING" | "PROCESSING" | "READY" | "FAILED";
  rows: number | null;
  cols: number | null;
  sizeBytes: number | null;
  createdAt: string;
  updatedAt: string;
}

export interface DatasetColumnItem {
  id: string;
  name: string;
  position: number;
  inferredType: ColumnSemanticType;
  userType: ColumnSemanticType | null;
  effectiveType: ColumnSemanticType;
  inferredSubType: ColumnSubType | null;
  userSubType: ColumnSubType | null;
  effectiveSubType: ColumnSubType | null;
  unit: string | null;
  stats: ColumnProfile | null;
}

export interface DatasetOverviewResponse {
  dataset: DatasetSummary;
  version: {
    id: string;
    rows: number | null;
    cols: number | null;
    sizeBytes: number | null;
    parquetPath: string | null;
    profilePath: string | null;
    createdAt: string;
  } | null;
  columns: DatasetColumnItem[];
  profile: DatasetProfile | null;
}

export interface DatasetPreviewResponse {
  columns: string[];
  rows: Array<Record<string, unknown>>;
  total_rows: number;
  page: number;
  limit: number;
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.sessionStorage.setItem(TOKEN_KEY, token);
  } else {
    window.sessionStorage.removeItem(TOKEN_KEY);
  }
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });

  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const err = (await res.json()) as { message?: string | string[] };
      if (Array.isArray(err.message)) message = err.message.join(", ");
      else if (err.message) message = err.message;
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(message);
  }

  return (await res.json()) as T;
}

export const api = {
  getReadiness: () => apiFetch<HealthCheckResponse>("/health/ready"),

  register: (payload: {
    email: string;
    password: string;
    name?: string;
    workspaceName?: string;
  }) =>
    apiFetch<AuthResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  login: (payload: { email: string; password: string }) =>
    apiFetch<AuthResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  me: () => apiFetch<{ user: AuthUser; workspaces: AuthWorkspace[] }>("/auth/me"),

  listDatasets: (workspaceId?: string) =>
    apiFetch<{ workspaceId: string; datasets: DatasetSummary[] }>(
      workspaceId
        ? `/datasets?workspaceId=${encodeURIComponent(workspaceId)}`
        : "/datasets",
    ),

  createDataset: (payload: {
    name: string;
    filename: string;
    contentType?: string;
    sheetName?: string;
    recordsPath?: string;
    workspaceId?: string;
  }) =>
    apiFetch<{
      dataset: { id: string; name: string; status: string };
      version: { id: string; rawPath: string };
      uploadUrl: string;
      storageDriver: string;
    }>("/datasets", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  importApiDataset: (payload: {
    name: string;
    url: string;
    method?: "GET" | "POST";
    bearerToken?: string;
    recordsPath?: string;
    workspaceId?: string;
  }) =>
    apiFetch<{
      datasetId: string;
      versionId: string;
      jobId: string;
      status: string;
    }>("/datasets/import-api", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  uploadToPresignedUrl: async (uploadUrl: string, file: File): Promise<void> => {
    const res = await fetch(uploadUrl, {
      method: "PUT",
      headers: { "Content-Type": file.type || "application/octet-stream" },
      body: file,
    });
    if (!res.ok) {
      throw new Error(`Upload lên storage thất bại (HTTP ${res.status})`);
    }
  },

  completeDatasetUpload: (datasetId: string) =>
    apiFetch<{ datasetId: string; jobId: string; status: string }>(
      `/datasets/${datasetId}/complete`,
      { method: "POST" },
    ),

  getJob: (jobId: string) =>
    apiFetch<{ id: string; status: string; error: string | null }>(
      `/jobs/${jobId}`,
    ),

  getDatasetOverview: (datasetId: string) =>
    apiFetch<DatasetOverviewResponse>(`/datasets/${datasetId}/overview`),

  updateColumnType: (
    datasetId: string,
    columnName: string,
    payload: {
      userType?: ColumnSemanticType;
      userSubType?: ColumnSubType;
    },
  ) =>
    apiFetch<{
      id: string;
      name: string;
      inferredType: ColumnSemanticType;
      userType: ColumnSemanticType | null;
      effectiveType: ColumnSemanticType;
      inferredSubType: ColumnSubType | null;
      userSubType: ColumnSubType | null;
      effectiveSubType: ColumnSubType | null;
    }>(`/datasets/${datasetId}/columns/${encodeURIComponent(columnName)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  getDatasetPreview: (datasetId: string, page = 1, limit = 20) =>
    apiFetch<DatasetPreviewResponse>(
      `/datasets/${datasetId}/preview?page=${page}&limit=${limit}`,
    ),

  createChart: (datasetId: string, request: ChartRequest) =>
    apiFetch<ChartPayload>(`/datasets/${datasetId}/charts`, {
      method: "POST",
      body: JSON.stringify(request),
    }),

  getVisualBoard: (datasetId: string) =>
    apiFetch<VisualBoardResponse>(`/datasets/${datasetId}/visual-board`, {
      method: "POST",
    }),

  runBusinessAnalysis: (datasetId: string, mapping?: BusinessColumnMapping) =>
    apiFetch<BusinessAnalysisReport>(
      `/datasets/${datasetId}/business-analysis`,
      {
        method: "POST",
        body: JSON.stringify(mapping ? { mapping } : {}),
      },
    ),

  cleanDataset: (datasetId: string, payload: CleanDatasetRequest) =>
    apiFetch<{
      datasetId: string;
      parentVersionId: string;
      versionId: string;
      jobId: string;
    }>(`/datasets/${datasetId}/clean`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listDatasetVersions: (datasetId: string) =>
    apiFetch<{
      currentVersionId: string | null;
      versions: DatasetVersionItem[];
    }>(`/datasets/${datasetId}/versions`),

  activateDatasetVersion: (datasetId: string, versionId: string) =>
    apiFetch<{
      datasetId: string;
      currentVersionId: string;
      rows: number | null;
      cols: number | null;
    }>(`/datasets/${datasetId}/versions/${versionId}/activate`, {
      method: "POST",
    }),

  // Data Catalog v1
  listCatalog: (params?: { q?: string; category?: string; domain?: string }) => {
    const qs = new URLSearchParams();
    if (params?.q) qs.set("q", params.q);
    if (params?.category) qs.set("category", params.category);
    if (params?.domain) qs.set("domain", params.domain);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<{ total: number; items: CatalogDatasetItem[] }>(
      `/catalog${suffix}`,
    );
  },

  importCatalogDataset: (slug: string, name?: string) =>
    apiFetch<ImportCatalogDatasetResponse>(
      `/catalog/${encodeURIComponent(slug)}/import`,
      {
        method: "POST",
        body: JSON.stringify(name ? { name } : {}),
      },
    ),

  // Unified Tool Layer (/v1/tools)
  listTools: (format: ToolExportFormat = "raw") =>
    apiFetch<{
      version?: string;
      format: ToolExportFormat;
      count: number;
      tools: ToolDescriptor[];
    }>(`/v1/tools?format=${format}`),

  exportToolDefinitions: (format: ToolExportFormat) =>
    apiFetch<Record<string, unknown>>(`/v1/tools?format=${format}`),

  invokeTool: <TResult = unknown>(
    toolName: string,
    input: Record<string, unknown>,
    mode: ToolResponseMode = "full",
  ) =>
    apiFetch<ToolInvokeResponse<TResult>>(
      `/v1/tools/${encodeURIComponent(toolName)}/invoke?mode=${mode}`,
      {
        method: "POST",
        body: JSON.stringify(input),
      },
    ),

  listToolAuditLogs: (limit = 30) =>
    apiFetch<{ workspaceId: string; logs: ToolAuditLogItem[] }>(
      `/v1/tools/audit-logs?limit=${limit}`,
    ),

  // Workspace B2B API Keys
  listApiKeys: (workspaceId?: string) =>
    apiFetch<{ workspaceId: string; apiKeys: ApiKeyItem[] }>(
      workspaceId
        ? `/api-keys?workspaceId=${encodeURIComponent(workspaceId)}`
        : "/api-keys",
    ),

  createApiKey: (payload: {
    name: string;
    scopes?: ApiKeyScope[];
    rateLimitPerMin?: number;
    expiresInDays?: number;
    workspaceId?: string;
  }) =>
    apiFetch<CreateApiKeyResponse>("/api-keys", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  revokeApiKey: (keyId: string) =>
    apiFetch<ApiKeyItem>(`/api-keys/${encodeURIComponent(keyId)}`, {
      method: "DELETE",
    }),
};
