import { Injectable, ServiceUnavailableException } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import {
  BusinessAnalysisReport,
  BusinessColumnMapping,
  ChartKindRequest,
  ChartOptions,
  ChartPayload,
  ColumnSemanticType,
  ColumnSubType,
  CreateInternalJobRequest,
  DomainPackDescriptor,
  HealthCheckResponse,
  INTERNAL_AUTH_HEADERS,
  JobAcceptedResponse,
  VisualBoardResponse,
} from '@pipeverse/contracts';
import { signInternalRequest } from '../common/security/internal-signature';

@Injectable()
export class PythonClientService {
  private readonly baseUrl: string;
  private readonly internalSecret: string;
  private readonly defaultTimeoutMs: number;

  constructor(private readonly config: ConfigService) {
    this.baseUrl = this.config
      .get<string>('PYTHON_SERVICE_URL', 'http://127.0.0.1:8000')
      .replace(/\/+$/, '');
    this.internalSecret = this.config.get<string>('INTERNAL_SERVICE_SECRET') ?? '';
    this.defaultTimeoutMs = Number(this.config.get<string>('PYTHON_HTTP_TIMEOUT_MS', '8000'));
  }

  private async request<T>(options: {
    method: 'GET' | 'POST';
    path: string;
    body?: unknown;
    workspaceId?: string;
    timeoutMs?: number;
    retries?: number;
  }): Promise<T> {
    const { method, path, body, workspaceId, timeoutMs = this.defaultTimeoutMs } = options;
    const retries = options.retries ?? (method === 'GET' ? 2 : 0);
    const rawBody = body !== undefined ? JSON.stringify(body) : '';

    let lastError: unknown;
    for (let attempt = 0; attempt <= retries; attempt++) {
      const { timestamp, signature } = signInternalRequest(
        this.internalSecret,
        method,
        path,
        rawBody,
      );

      const headers: Record<string, string> = {
        [INTERNAL_AUTH_HEADERS.TIMESTAMP]: timestamp,
        [INTERNAL_AUTH_HEADERS.SIGNATURE]: signature,
        Accept: 'application/json',
      };
      if (rawBody) {
        headers['Content-Type'] = 'application/json';
      }
      if (workspaceId) {
        headers[INTERNAL_AUTH_HEADERS.WORKSPACE_ID] = workspaceId;
      }

      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeoutMs);
      try {
        const res = await fetch(`${this.baseUrl}${path}`, {
          method,
          headers,
          body: rawBody || undefined,
          signal: controller.signal,
        });
        clearTimeout(timer);

        if (!res.ok) {
          const text = await res.text();
          throw new Error(`Python service HTTP ${res.status}: ${text.slice(0, 200)}`);
        }
        return (await res.json()) as T;
      } catch (err) {
        clearTimeout(timer);
        lastError = err;
        if (attempt < retries) {
          await new Promise((r) => setTimeout(r, 150 * (attempt + 1)));
        }
      }
    }

    const detail = lastError instanceof Error ? lastError.message : 'Python service unreachable';
    throw new ServiceUnavailableException(detail);
  }

  async getHealth(): Promise<HealthCheckResponse> {
    return this.request<HealthCheckResponse>({
      method: 'GET',
      path: '/internal/health',
      timeoutMs: 3000,
      retries: 1,
    });
  }

  async submitJob(payload: CreateInternalJobRequest): Promise<JobAcceptedResponse> {
    return this.request<JobAcceptedResponse>({
      method: 'POST',
      path: '/internal/jobs',
      body: payload,
      workspaceId: payload.workspace_id,
      retries: 0,
    });
  }

  async getPacks(): Promise<{ packs: DomainPackDescriptor[] }> {
    return this.request<{ packs: DomainPackDescriptor[] }>({
      method: 'GET',
      path: '/internal/packs',
    });
  }

  async queryPreview(payload: {
    workspace_id: string;
    parquet_path: string;
    page: number;
    limit: number;
  }): Promise<{
    columns: string[];
    rows: Array<Record<string, unknown>>;
    total_rows: number;
    page: number;
    limit: number;
  }> {
    return this.request({
      method: 'POST',
      path: '/internal/query',
      body: payload,
      workspaceId: payload.workspace_id,
      timeoutMs: 10_000,
      retries: 1,
    });
  }

  async generateChart(payload: {
    workspace_id: string;
    parquet_path: string;
    kind: ChartKindRequest;
    columns: string[];
    column_types: Record<string, ColumnSemanticType>;
    column_sub_types?: Record<string, ColumnSubType>;
    filters?: Array<Record<string, unknown>>;
    options?: ChartOptions;
  }): Promise<ChartPayload> {
    return this.request<ChartPayload>({
      method: 'POST',
      path: '/internal/charts',
      body: payload,
      workspaceId: payload.workspace_id,
      timeoutMs: 12_000,
      retries: 1,
    });
  }

  async generateVisualBoard(payload: {
    workspace_id: string;
    parquet_path: string;
    column_types: Record<string, ColumnSemanticType>;
    column_sub_types: Record<string, ColumnSubType>;
  }): Promise<VisualBoardResponse> {
    return this.request<VisualBoardResponse>({
      method: 'POST',
      path: '/internal/visual-board',
      body: payload,
      workspaceId: payload.workspace_id,
      timeoutMs: 20_000,
      retries: 1,
    });
  }

  async runBusinessAnalysis(payload: {
    workspace_id: string;
    parquet_path: string;
    column_types: Record<string, ColumnSemanticType>;
    column_sub_types: Record<string, ColumnSubType>;
    mapping?: BusinessColumnMapping;
  }): Promise<BusinessAnalysisReport> {
    return this.request<BusinessAnalysisReport>({
      method: 'POST',
      path: '/internal/business-analysis',
      body: payload,
      workspaceId: payload.workspace_id,
      timeoutMs: 15_000,
      retries: 1,
    });
  }
}
