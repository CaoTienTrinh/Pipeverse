import {
  BadRequestException,
  ForbiddenException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import type {
  BusinessColumnMapping,
  ChartKindRequest,
  ChartOptions,
  ChartPayload,
  CleaningExecutionReport,
  CleaningStep,
  ColumnProfile,
  ColumnSemanticType,
  ColumnSubType,
  CompactChartSummary,
  DatasetProfile,
  DatasetVersionItem,
  ToolAuditLogItem,
  ToolCallerType,
  ToolInvokeResponse,
  ToolResponseMode,
} from '@pipeverse/contracts';
import {
  DatasetSource,
  DatasetStatus,
  JobStatus,
  JobType,
  Prisma,
} from '@prisma/client';
import { CatalogService } from '../catalog/catalog.service';
import type { WorkspaceCaller } from '../common/security/workspace-caller.guard';
import { PrismaService } from '../prisma/prisma.service';
import { PythonClientService } from '../python-client/python-client.service';
import { StorageService } from '../storage/storage.service';
import { ToolRegistryService } from './tool-registry.service';

interface PinnedVersionContext {
  datasetId: string;
  datasetName: string;
  datasetSource: string;
  datasetStatus: string;
  datasetDomainPack: string | null;
  versionId: string;
  parquetPath: string;
  profilePath: string | null;
  rows: number | null;
  cols: number | null;
  columnTypes: Record<string, ColumnSemanticType>;
  columnSubTypes: Record<string, ColumnSubType>;
  columnsList: Array<{
    id: string;
    name: string;
    position: number;
    inferredType: string;
    userType: string | null;
    effectiveType: ColumnSemanticType;
    inferredSubType: string | null;
    userSubType: string | null;
    effectiveSubType: ColumnSubType | null;
    unit: string | null;
    stats: ColumnProfile | null;
  }>;
}

@Injectable()
export class ToolsService {
  constructor(
    private readonly registry: ToolRegistryService,
    private readonly prisma: PrismaService,
    private readonly storage: StorageService,
    private readonly pythonClient: PythonClientService,
    private readonly catalogService: CatalogService,
  ) {}

  static toCompactChart(
    chart: ChartPayload | null | undefined,
  ): CompactChartSummary | null {
    if (!chart) return null;
    return {
      type: chart.type,
      title: chart.title,
      subtitle: chart.subtitle ?? null,
      columns: chart.columns,
      stats: chart.stats,
      meta: chart.meta,
      hints: chart.hints,
    };
  }

  private sanitizeParamsForAudit(
    params: Record<string, unknown>,
  ): Record<string, unknown> {
    const cleaned: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(params)) {
      if (
        k.toLowerCase().includes('token') ||
        k.toLowerCase().includes('secret') ||
        k.toLowerCase().includes('header') ||
        k.toLowerCase().includes('password')
      ) {
        cleaned[k] = '[REDACTED]';
      } else {
        cleaned[k] = v;
      }
    }
    return cleaned;
  }

  private async resolvePinnedVersion(
    workspaceId: string,
    input: Record<string, unknown>,
  ): Promise<PinnedVersionContext> {
    const requestedVersionId =
      typeof input.datasetVersionId === 'string' &&
      input.datasetVersionId.trim()
        ? input.datasetVersionId.trim()
        : undefined;
    const requestedDatasetId =
      typeof input.datasetId === 'string' && input.datasetId.trim()
        ? input.datasetId.trim()
        : undefined;

    if (!requestedVersionId && !requestedDatasetId) {
      throw new BadRequestException(
        'Provide either datasetVersionId (recommended) or datasetId',
      );
    }

    const version = requestedVersionId
      ? await this.prisma.datasetVersion.findFirst({
          where: {
            id: requestedVersionId,
            dataset: { workspaceId },
            ...(requestedDatasetId ? { datasetId: requestedDatasetId } : {}),
          },
          include: {
            dataset: true,
            columns: { orderBy: { position: 'asc' } },
          },
        })
      : await (async () => {
          const ds = await this.prisma.dataset.findFirst({
            where: { id: requestedDatasetId, workspaceId },
            select: { currentVersionId: true },
          });
          if (!ds?.currentVersionId) {
            throw new NotFoundException(
              `Ready dataset '${requestedDatasetId}' not found in workspace`,
            );
          }
          return this.prisma.datasetVersion.findFirst({
            where: { id: ds.currentVersionId, datasetId: requestedDatasetId },
            include: {
              dataset: true,
              columns: { orderBy: { position: 'asc' } },
            },
          });
        })();

    if (!version || !version.parquetPath) {
      throw new NotFoundException(
        'Pinned dataset version not found or Parquet file is not ready',
      );
    }

    const columnTypes: Record<string, ColumnSemanticType> = {};
    const columnSubTypes: Record<string, ColumnSubType> = {};
    const columnsList = version.columns.map((c) => {
      const stats = (c.statsJson as ColumnProfile | null) ?? null;
      const effType = (c.userType ?? c.inferredType) as ColumnSemanticType;
      const effSub = ((c.userSubType ??
        c.inferredSubType ??
        stats?.sub_type) ??
        null) as ColumnSubType | null;
      columnTypes[c.name] = effType;
      if (effSub) {
        columnSubTypes[c.name] = effSub;
      }
      return {
        id: c.id,
        name: c.name,
        position: c.position,
        inferredType: c.inferredType,
        userType: c.userType,
        effectiveType: effType,
        inferredSubType: c.inferredSubType,
        userSubType: c.userSubType,
        effectiveSubType: effSub,
        unit: stats?.unit ?? null,
        stats,
      };
    });

    return {
      datasetId: version.dataset.id,
      datasetName: version.dataset.name,
      datasetSource: version.dataset.source,
      datasetStatus: version.dataset.status,
      datasetDomainPack: version.dataset.domainPack,
      versionId: version.id,
      parquetPath: version.parquetPath,
      profilePath: version.profilePath,
      rows: version.rows,
      cols: version.cols,
      columnTypes,
      columnSubTypes,
      columnsList,
    };
  }

  async listAuditLogs(
    workspaceId: string,
    limit = 30,
  ): Promise<{ workspaceId: string; logs: ToolAuditLogItem[] }> {
    const safeLimit = Math.min(100, Math.max(1, Math.floor(limit)));
    const rows = await this.prisma.toolAuditLog.findMany({
      where: { workspaceId },
      include: { apiKey: { select: { keyPrefix: true } } },
      orderBy: { createdAt: 'desc' },
      take: safeLimit,
    });

    return {
      workspaceId,
      logs: rows.map((r) => ({
        id: r.id,
        toolName: r.toolName,
        callerType: r.callerType as ToolCallerType,
        apiKeyPrefix: r.apiKey?.keyPrefix ?? null,
        datasetVersionId: r.datasetVersionId,
        status: r.status === 'ok' ? 'ok' : 'error',
        durationMs: r.durationMs,
        errorMessage: r.errorMessage,
        createdAt: r.createdAt.toISOString(),
      })),
    };
  }

  async invoke(
    caller: WorkspaceCaller,
    rawToolName: string,
    rawInput: Record<string, unknown> | undefined,
    options?: { responseMode?: ToolResponseMode },
  ): Promise<ToolInvokeResponse<unknown>> {
    const startMs = Date.now();
    const input: Record<string, unknown> =
      rawInput && typeof rawInput === 'object' ? { ...rawInput } : {};
    const responseMode: ToolResponseMode = options?.responseMode ?? 'full';

    const { canonical, implicitSection } =
      this.registry.resolveCanonicalName(rawToolName);
    const descriptor = this.registry.getTool(canonical);
    if (!descriptor) {
      throw new NotFoundException(`Unknown tool '${rawToolName}'`);
    }

    if (
      descriptor.requiredScope === 'tools:write' &&
      !caller.scopes.includes('tools:write')
    ) {
      throw new ForbiddenException(
        `Tool '${descriptor.name}' requires 'tools:write' scope`,
      );
    }

    if (implicitSection && !input.section) {
      input.section = implicitSection;
    }

    let resolvedDatasetId: string | null = null;
    let resolvedVersionId: string | null = null;

    try {
      let summary = '';
      let result: unknown = {};
      let chart: ChartPayload | null = null;
      let rowsTotal: number | null = null;
      let rowsUsed: number | null = null;
      let method: string | null = null;
      let caveats: string[] = [];
      let jobId: string | null = null;

      switch (descriptor.name) {
        case 'search_catalog': {
          const catRes = await this.catalogService.listCatalog({
            q: typeof input.q === 'string' ? input.q : undefined,
            category:
              typeof input.category === 'string' ? input.category : undefined,
            domain: typeof input.domain === 'string' ? input.domain : undefined,
            datasetKind:
              typeof input.datasetKind === 'string'
                ? input.datasetKind
                : undefined,
          });
          summary = `Tìm thấy ${catRes.total} bộ dữ liệu trong Data Catalog.`;
          result = catRes;
          method = 'catalog_query';
          break;
        }

        case 'describe_dataset': {
          const ctx = await this.resolvePinnedVersion(caller.workspaceId, input);
          resolvedDatasetId = ctx.datasetId;
          resolvedVersionId = ctx.versionId;
          rowsTotal = ctx.rows;
          rowsUsed = ctx.rows;
          summary = `Dataset '${ctx.datasetName}' (phiên bản ${ctx.versionId}): ${ctx.rows ?? 0} dòng × ${ctx.cols ?? 0} cột.`;
          result = {
            datasetId: ctx.datasetId,
            datasetVersionId: ctx.versionId,
            name: ctx.datasetName,
            source: ctx.datasetSource,
            status: ctx.datasetStatus,
            domainPack: ctx.datasetDomainPack,
            rows: ctx.rows,
            cols: ctx.cols,
            columns: ctx.columnsList.map((c) => ({
              name: c.name,
              type: c.effectiveType,
              subType: c.effectiveSubType,
              unit: c.unit,
              missingRatio: c.stats?.missing ?? 0,
              unique: c.stats?.unique ?? null,
            })),
          };
          method = 'version_metadata_lookup';
          break;
        }

        case 'preview_dataset': {
          const ctx = await this.resolvePinnedVersion(caller.workspaceId, input);
          resolvedDatasetId = ctx.datasetId;
          resolvedVersionId = ctx.versionId;
          const page = typeof input.page === 'number' ? input.page : 1;
          const limit = typeof input.limit === 'number' ? input.limit : 20;
          const safePage = Math.max(1, Math.floor(page));
          const safeLimit = Math.min(100, Math.max(1, Math.floor(limit)));
          const preview = await this.pythonClient.queryPreview({
            workspace_id: caller.workspaceId,
            parquet_path: ctx.parquetPath,
            page: safePage,
            limit: safeLimit,
          });
          rowsTotal = preview.total_rows;
          rowsUsed = preview.rows.length;
          summary = `Trả về ${preview.rows.length} dòng (trang ${safePage}) trên tổng ${preview.total_rows} dòng của '${ctx.datasetName}'.`;
          result = preview;
          method = 'duckdb_parquet_slice';
          break;
        }

        case 'import_catalog_dataset': {
          const slug = typeof input.slug === 'string' ? input.slug.trim() : '';
          if (!slug) {
            throw new BadRequestException("Field 'slug' is required");
          }
          const customName =
            typeof input.name === 'string' ? input.name : undefined;
          const imported = await this.catalogService.importToWorkspace(
            caller.workspaceId,
            slug,
            customName,
          );
          resolvedDatasetId = imported.datasetId;
          resolvedVersionId = imported.datasetVersionId;
          rowsTotal = imported.rows;
          rowsUsed = imported.rows;
          summary = `Đã thêm '${imported.name}' (${imported.rows} dòng × ${imported.cols} cột) vào Workspace với phiên bản ${imported.datasetVersionId}.`;
          result = imported;
          method = 'catalog_parquet_materialize';
          break;
        }

        case 'import_api': {
          const name = typeof input.name === 'string' ? input.name.trim() : '';
          const url = typeof input.url === 'string' ? input.url.trim() : '';
          if (!name || !url) {
            throw new BadRequestException("Fields 'name' and 'url' are required");
          }
          const apiMethod = input.method === 'POST' ? 'POST' : 'GET';
          const recordsPath =
            typeof input.recordsPath === 'string' && input.recordsPath.trim()
              ? input.recordsPath.trim()
              : null;
          const transientHeaders: Record<string, string> = {};
          if (typeof input.bearerToken === 'string' && input.bearerToken.trim()) {
            transientHeaders.Authorization = `Bearer ${input.bearerToken.trim()}`;
          }

          const { dataset, version, job, parquetPath, profilePath } =
            await this.prisma.$transaction(async (tx) => {
              const ds = await tx.dataset.create({
                data: {
                  workspaceId: caller.workspaceId,
                  name,
                  source: DatasetSource.API,
                  status: DatasetStatus.PROCESSING,
                },
              });
              const ver = await tx.datasetVersion.create({
                data: {
                  datasetId: ds.id,
                  createdByStep: {
                    sourceType: 'api',
                    apiUrl: url,
                    method: apiMethod,
                    recordsPath,
                  } as Prisma.InputJsonValue,
                },
              });
              const pPath = this.storage.buildWorkspaceKey(
                caller.workspaceId,
                'parquet',
                ds.id,
                `${ver.id}.parquet`,
              );
              const profPath = this.storage.buildWorkspaceKey(
                caller.workspaceId,
                'profiles',
                ds.id,
                `${ver.id}.profile.json`,
              );
              const createdJob = await tx.job.create({
                data: {
                  workspaceId: caller.workspaceId,
                  datasetVersionId: ver.id,
                  type: JobType.INGEST,
                  status: JobStatus.QUEUED,
                  inputJson: {
                    source_type: 'api',
                    api_url: url,
                    api_method: apiMethod,
                    records_path: recordsPath,
                    parquet_path: pPath,
                    profile_path: profPath,
                  } as Prisma.InputJsonValue,
                  startedAt: new Date(),
                },
              });
              return {
                dataset: ds,
                version: ver,
                job: createdJob,
                parquetPath: pPath,
                profilePath: profPath,
              };
            });

          await this.pythonClient.submitJob({
            job_id: job.id,
            workspace_id: caller.workspaceId,
            dataset_version_id: version.id,
            type: 'ingest',
            params: {
              source_type: 'api',
              api_url: url,
              api_method: apiMethod,
              api_headers: transientHeaders,
              records_path: recordsPath,
              parquet_path: parquetPath,
              profile_path: profilePath,
            },
          });

          resolvedDatasetId = dataset.id;
          resolvedVersionId = version.id;
          jobId = job.id;
          summary = `Đã xếp hàng tiến trình nạp dữ liệu REST API (jobId = ${job.id}) cho dataset '${dataset.name}'.`;
          result = {
            datasetId: dataset.id,
            datasetVersionId: version.id,
            jobId: job.id,
            status: 'PROCESSING',
          };
          method = 'async_api_ingest';
          caveats = [
            'Tiến trình chạy bất đồng bộ; kiểm tra trạng thái qua GET /jobs/:id trước khi phân tích.',
          ];
          break;
        }

        case 'profile_dataset': {
          const ctx = await this.resolvePinnedVersion(caller.workspaceId, input);
          resolvedDatasetId = ctx.datasetId;
          resolvedVersionId = ctx.versionId;
          const profile = ctx.profilePath
            ? await this.storage.readJson<DatasetProfile>(ctx.profilePath)
            : null;
          if (!profile) {
            throw new NotFoundException('Dataset profile JSON not found');
          }
          rowsTotal = profile.rows;
          rowsUsed = profile.rows;
          summary = `Hồ sơ '${ctx.datasetName}' (${profile.dataset_kind}): ${profile.rows} dòng × ${profile.cols} cột, ${profile.warnings.length} cảnh báo chất lượng.`;
          result = profile;
          method = 'parquet_profile_reader';
          caveats = profile.warnings
            .map((w) => w.message)
            .filter((m): m is string => Boolean(m));
          break;
        }

        case 'override_column_type': {
          const ctx = await this.resolvePinnedVersion(caller.workspaceId, input);
          resolvedDatasetId = ctx.datasetId;
          resolvedVersionId = ctx.versionId;
          const colName =
            typeof input.columnName === 'string' ? input.columnName.trim() : '';
          const userType =
            typeof input.userType === 'string' ? input.userType : undefined;
          const userSubType =
            typeof input.userSubType === 'string'
              ? input.userSubType
              : undefined;
          if (!colName || (!userType && !userSubType)) {
            throw new BadRequestException(
              'Provide columnName and userType or userSubType',
            );
          }

          const existing = await this.prisma.column.findUnique({
            where: {
              versionId_name: { versionId: ctx.versionId, name: colName },
            },
          });
          if (!existing) {
            throw new NotFoundException(`Column '${colName}' not found`);
          }
          const updated = await this.prisma.column.update({
            where: { id: existing.id },
            data: {
              ...(userType ? { userType } : {}),
              ...(userSubType ? { userSubType } : {}),
            },
          });
          summary = `Đã cập nhật kiểu ngữ nghĩa cột '${colName}' thành '${updated.userType ?? updated.inferredType}'.`;
          result = {
            column: updated.name,
            effectiveType: updated.userType ?? updated.inferredType,
            effectiveSubType: updated.userSubType ?? updated.inferredSubType,
          };
          method = 'column_semantic_override';
          break;
        }

        case 'suggest_cleaning': {
          const ctx = await this.resolvePinnedVersion(caller.workspaceId, input);
          resolvedDatasetId = ctx.datasetId;
          resolvedVersionId = ctx.versionId;
          const profile = ctx.profilePath
            ? await this.storage.readJson<DatasetProfile>(ctx.profilePath)
            : null;
          const suggested = await this.pythonClient.suggestCleaning({
            workspace_id: caller.workspaceId,
            parquet_path: ctx.parquetPath,
            profile,
          });
          summary = suggested.summary;
          result = suggested.result;
          rowsTotal = suggested.rowsTotal;
          rowsUsed = suggested.rowsUsed;
          method = suggested.method;
          caveats = suggested.caveats;
          break;
        }

        case 'apply_cleaning': {
          const ctx = await this.resolvePinnedVersion(caller.workspaceId, input);
          resolvedDatasetId = ctx.datasetId;
          const steps = Array.isArray(input.steps)
            ? (input.steps as CleaningStep[])
            : [];
          if (steps.length === 0) {
            throw new BadRequestException(
              "Field 'steps' must be a non-empty array",
            );
          }
          const note =
            typeof input.note === 'string' && input.note.trim()
              ? input.note.trim()
              : null;

          const { newVersion, job } = await this.prisma.$transaction(
            async (tx) => {
              const ver = await tx.datasetVersion.create({
                data: {
                  datasetId: ctx.datasetId,
                  parentVersionId: ctx.versionId,
                  createdByStep: {
                    steps,
                    note,
                  } as unknown as Prisma.InputJsonValue,
                },
              });
              const targetParquetPath = this.storage.buildWorkspaceKey(
                caller.workspaceId,
                'parquet',
                ctx.datasetId,
                `${ver.id}.parquet`,
              );
              const targetProfilePath = this.storage.buildWorkspaceKey(
                caller.workspaceId,
                'profiles',
                ctx.datasetId,
                `${ver.id}.profile.json`,
              );
              const createdJob = await tx.job.create({
                data: {
                  workspaceId: caller.workspaceId,
                  datasetVersionId: ver.id,
                  type: JobType.CLEAN,
                  status: JobStatus.QUEUED,
                  inputJson: {
                    source_parquet_path: ctx.parquetPath,
                    target_parquet_path: targetParquetPath,
                    target_profile_path: targetProfilePath,
                    steps,
                    note,
                  } as unknown as Prisma.InputJsonValue,
                  startedAt: new Date(),
                },
              });
              return {
                newVersion: { ...ver, targetParquetPath, targetProfilePath },
                job: createdJob,
              };
            },
          );

          await this.pythonClient.submitJob({
            job_id: job.id,
            workspace_id: caller.workspaceId,
            dataset_version_id: newVersion.id,
            type: 'clean',
            params: {
              source_parquet_path: ctx.parquetPath,
              target_parquet_path: newVersion.targetParquetPath,
              target_profile_path: newVersion.targetProfilePath,
              steps,
              note,
            },
          });

          resolvedVersionId = newVersion.id;
          jobId = job.id;
          rowsTotal = ctx.rows;
          summary = `Đã khởi chạy làm sạch (${steps.length} bước) từ phiên bản ${ctx.versionId} -> phiên bản mới ${newVersion.id} (jobId = ${job.id}).`;
          result = {
            datasetId: ctx.datasetId,
            parentVersionId: ctx.versionId,
            newDatasetVersionId: newVersion.id,
            jobId: job.id,
          };
          method = 'immutable_parquet_clean';
          caveats = [
            'Phiên bản gốc được giữ nguyên; phiên bản mới sẽ tự động kích hoạt khi job hoàn tất.',
          ];
          break;
        }

        case 'list_versions': {
          const datasetId =
            typeof input.datasetId === 'string' ? input.datasetId.trim() : '';
          if (!datasetId) {
            throw new BadRequestException("Field 'datasetId' is required");
          }
          const dataset = await this.prisma.dataset.findFirst({
            where: { id: datasetId, workspaceId: caller.workspaceId },
            select: { id: true, name: true, currentVersionId: true },
          });
          if (!dataset) {
            throw new NotFoundException('Dataset not found');
          }
          resolvedDatasetId = dataset.id;
          resolvedVersionId = dataset.currentVersionId;
          const versionsAsc = await this.prisma.datasetVersion.findMany({
            where: { datasetId: dataset.id, parquetPath: { not: null } },
            orderBy: { createdAt: 'asc' },
          });
          const mapped: DatasetVersionItem[] = versionsAsc
            .map((v, idx) => ({
              id: v.id,
              versionNumber: idx + 1,
              parentVersionId: v.parentVersionId,
              isCurrent: v.id === dataset.currentVersionId,
              rows: v.rows,
              cols: v.cols,
              sizeBytes: v.sizeBytes !== null ? Number(v.sizeBytes) : null,
              createdByStep:
                (v.createdByStep as unknown as CleaningExecutionReport) ?? null,
              createdAt: v.createdAt.toISOString(),
            }))
            .reverse();
          summary = `Dataset '${dataset.name}' hiện có ${mapped.length} phiên bản Parquet sẵn sàng.`;
          result = {
            datasetId: dataset.id,
            currentVersionId: dataset.currentVersionId,
            versions: mapped,
          };
          method = 'version_lineage_list';
          break;
        }

        case 'rollback_version': {
          const datasetId =
            typeof input.datasetId === 'string' ? input.datasetId.trim() : '';
          const targetVersionId =
            typeof input.targetVersionId === 'string'
              ? input.targetVersionId.trim()
              : '';
          if (!datasetId || !targetVersionId) {
            throw new BadRequestException(
              "Fields 'datasetId' and 'targetVersionId' are required",
            );
          }
          const dataset = await this.prisma.dataset.findFirst({
            where: { id: datasetId, workspaceId: caller.workspaceId },
            select: { id: true, name: true },
          });
          if (!dataset) {
            throw new NotFoundException('Dataset not found');
          }
          const target = await this.prisma.datasetVersion.findFirst({
            where: {
              id: targetVersionId,
              datasetId: dataset.id,
              parquetPath: { not: null },
            },
          });
          if (!target) {
            throw new NotFoundException('Target ready version not found');
          }
          await this.prisma.dataset.update({
            where: { id: dataset.id },
            data: {
              currentVersionId: target.id,
              status: DatasetStatus.READY,
            },
          });
          resolvedDatasetId = dataset.id;
          resolvedVersionId = target.id;
          rowsTotal = target.rows;
          rowsUsed = target.rows;
          summary = `Đã chuyển phiên bản hiện hành của '${dataset.name}' về ${target.id} (${target.rows ?? 0} dòng).`;
          result = {
            datasetId: dataset.id,
            currentVersionId: target.id,
            rows: target.rows,
            cols: target.cols,
          };
          method = 'pointer_rollback';
          break;
        }

        case 'suggest_charts': {
          const ctx = await this.resolvePinnedVersion(caller.workspaceId, input);
          resolvedDatasetId = ctx.datasetId;
          resolvedVersionId = ctx.versionId;
          rowsTotal = ctx.rows;
          rowsUsed = ctx.rows;

          const numCols = ctx.columnsList
            .filter((c) => c.effectiveType === 'numeric')
            .map((c) => c.name);
          const catCols = ctx.columnsList
            .filter((c) => c.effectiveType === 'categorical')
            .map((c) => c.name);
          const dtCols = ctx.columnsList
            .filter((c) => c.effectiveType === 'datetime')
            .map((c) => c.name);
          const ordCols = ctx.columnsList
            .filter((c) => c.effectiveType === 'ordinal')
            .map((c) => c.name);

          const recommendations: Array<{
            kind: ChartKindRequest;
            columns: string[];
            reason: string;
          }> = [];
          if (dtCols[0] && numCols[0]) {
            recommendations.push({
              kind: 'timeseries',
              columns: [dtCols[0], numCols[0]],
              reason: 'Theo dõi xu hướng biến số theo thời gian.',
            });
          }
          if (catCols[0] && numCols[0]) {
            recommendations.push({
              kind: 'boxplot',
              columns: [catCols[0], numCols[0]],
              reason: 'So sánh phân phối và ngoại lai giữa các nhóm phân loại.',
            });
            recommendations.push({
              kind: 'treemap',
              columns: [catCols[0], numCols[0]],
              reason: 'Cơ cấu tỷ trọng đóng góp theo nhóm.',
            });
          }
          if (numCols.length >= 2) {
            recommendations.push({
              kind: 'scatter',
              columns: [numCols[0], numCols[1]],
              reason: 'Khám phá tương quan tuyến tính và điểm ngoại lai đôi.',
            });
            recommendations.push({
              kind: 'heatmap',
              columns: numCols.slice(0, 10),
              reason: 'Ma trận tương quan Pearson toàn diện.',
            });
          }
          if (ordCols.length >= 1) {
            recommendations.push({
              kind: 'likert',
              columns: ordCols.slice(0, 8),
              reason: 'Phân kỳ đồng thuận cho các biến thứ tự / Likert.',
            });
          }
          if (numCols[0]) {
            recommendations.push({
              kind: 'histogram',
              columns: [numCols[0]],
              reason: 'Kiểm tra hình dáng phân phối & độ lệch.',
            });
          }
          recommendations.push({
            kind: 'missing_matrix',
            columns: [],
            reason: 'Bản đồ mật độ dữ liệu khuyết thiếu toàn bảng.',
          });

          summary = `Đề xuất ${recommendations.length} cấu hình biểu đồ D3 phù hợp cho '${ctx.datasetName}'.`;
          result = { recommendations };
          method = 'semantic_chart_recommender';
          break;
        }

        case 'build_chart': {
          const ctx = await this.resolvePinnedVersion(caller.workspaceId, input);
          resolvedDatasetId = ctx.datasetId;
          resolvedVersionId = ctx.versionId;
          const kind =
            typeof input.kind === 'string'
              ? (input.kind as ChartKindRequest)
              : 'auto';
          const columns = Array.isArray(input.columns)
            ? input.columns.map(String)
            : [];
          const built = await this.pythonClient.generateChart({
            workspace_id: caller.workspaceId,
            parquet_path: ctx.parquetPath,
            kind,
            columns,
            column_types: ctx.columnTypes,
            column_sub_types: ctx.columnSubTypes,
            options:
              input.options && typeof input.options === 'object'
                ? (input.options as ChartOptions)
                : undefined,
          });
          chart = built;
          rowsTotal = ctx.rows;
          rowsUsed = built.meta.rowsUsed;
          summary = `Đã dựng biểu đồ D3 '${built.type}' (${built.title}) trên ${built.meta.rowsUsed} dòng.`;
          result = {
            chartType: built.type,
            title: built.title,
            stats: built.stats,
          };
          method = `d3_chart_${built.type}`;
          if (built.meta.sampled) {
            caveats.push(
              `Biểu đồ sử dụng mẫu đại diện (${built.meta.rowsUsed} dòng) để tối ưu tốc độ hiển thị.`,
            );
          }
          break;
        }

        case 'build_board': {
          const ctx = await this.resolvePinnedVersion(caller.workspaceId, input);
          resolvedDatasetId = ctx.datasetId;
          resolvedVersionId = ctx.versionId;
          const board = await this.pythonClient.generateVisualBoard({
            workspace_id: caller.workspaceId,
            parquet_path: ctx.parquetPath,
            column_types: ctx.columnTypes,
            column_sub_types: ctx.columnSubTypes,
          });
          rowsTotal = ctx.rows;
          rowsUsed = ctx.rows;
          summary = `Đã sinh Visual Board tự động gồm ${board.totalCharts} biểu đồ phủ ${board.totalColumnsCovered}/${board.datasetCols} cột.`;
          result =
            responseMode === 'compact'
              ? {
                  generatedAt: board.generatedAt,
                  totalCharts: board.totalCharts,
                  totalColumnsCovered: board.totalColumnsCovered,
                  datasetCols: board.datasetCols,
                  items: board.items.map((it) => ({
                    id: it.id,
                    section: it.section,
                    columnRef: it.columnRef,
                    chartCompact: ToolsService.toCompactChart(it.payload),
                  })),
                }
              : board;
          method = 'single_pass_visual_board';
          break;
        }

        case 'describe_stats': {
          const ctx = await this.resolvePinnedVersion(caller.workspaceId, input);
          resolvedDatasetId = ctx.datasetId;
          resolvedVersionId = ctx.versionId;
          const columns = Array.isArray(input.columns)
            ? input.columns.map(String)
            : undefined;
          const out = await this.pythonClient.runDescribeStats({
            workspace_id: caller.workspaceId,
            parquet_path: ctx.parquetPath,
            columns,
            column_types: ctx.columnTypes,
            column_sub_types: ctx.columnSubTypes,
          });
          summary = out.summary;
          result = out.result;
          rowsTotal = out.rowsTotal;
          rowsUsed = out.rowsUsed;
          method = out.method;
          caveats = out.caveats;
          break;
        }

        case 'compare_groups': {
          const ctx = await this.resolvePinnedVersion(caller.workspaceId, input);
          resolvedDatasetId = ctx.datasetId;
          resolvedVersionId = ctx.versionId;
          const valueColumn =
            typeof input.valueColumn === 'string'
              ? input.valueColumn.trim()
              : '';
          const groupColumn =
            typeof input.groupColumn === 'string'
              ? input.groupColumn.trim()
              : '';
          if (!valueColumn || !groupColumn) {
            throw new BadRequestException(
              "Fields 'valueColumn' and 'groupColumn' are required",
            );
          }
          const test =
            typeof input.test === 'string' &&
            ['auto', 'ttest', 'anova', 'mannwhitney', 'kruskal'].includes(
              input.test,
            )
              ? (input.test as
                  | 'auto'
                  | 'ttest'
                  | 'anova'
                  | 'mannwhitney'
                  | 'kruskal')
              : 'auto';
          const alpha =
            typeof input.alpha === 'number' &&
            input.alpha > 0 &&
            input.alpha < 0.5
              ? input.alpha
              : 0.05;

          const out = await this.pythonClient.runCompareGroups({
            workspace_id: caller.workspaceId,
            parquet_path: ctx.parquetPath,
            value_column: valueColumn,
            group_column: groupColumn,
            test,
            alpha,
            column_types: ctx.columnTypes,
            column_sub_types: ctx.columnSubTypes,
          });

          await this.prisma.analysis.create({
            data: {
              datasetVersionId: ctx.versionId,
              kind: 'compare_groups',
              paramsJson: {
                valueColumn,
                groupColumn,
                test,
                alpha,
              } as Prisma.InputJsonValue,
            },
          });

          summary = out.summary;
          result = out.result;
          chart = out.chart;
          rowsTotal = out.rowsTotal;
          rowsUsed = out.rowsUsed;
          method = out.method;
          caveats = out.caveats;
          break;
        }

        case 'correlate': {
          const ctx = await this.resolvePinnedVersion(caller.workspaceId, input);
          resolvedDatasetId = ctx.datasetId;
          resolvedVersionId = ctx.versionId;
          const xColumn =
            typeof input.xColumn === 'string' && input.xColumn.trim()
              ? input.xColumn.trim()
              : undefined;
          const yColumn =
            typeof input.yColumn === 'string' && input.yColumn.trim()
              ? input.yColumn.trim()
              : undefined;
          const columns = Array.isArray(input.columns)
            ? input.columns.map(String)
            : undefined;
          const corrMethod =
            typeof input.method === 'string' &&
            ['auto', 'pearson', 'spearman'].includes(input.method)
              ? (input.method as 'auto' | 'pearson' | 'spearman')
              : 'auto';
          const alpha =
            typeof input.alpha === 'number' &&
            input.alpha > 0 &&
            input.alpha < 0.5
              ? input.alpha
              : 0.05;

          const out = await this.pythonClient.runCorrelate({
            workspace_id: caller.workspaceId,
            parquet_path: ctx.parquetPath,
            x_column: xColumn,
            y_column: yColumn,
            columns,
            method: corrMethod,
            alpha,
            column_types: ctx.columnTypes,
            column_sub_types: ctx.columnSubTypes,
          });

          await this.prisma.analysis.create({
            data: {
              datasetVersionId: ctx.versionId,
              kind: 'correlate',
              paramsJson: {
                xColumn: xColumn ?? null,
                yColumn: yColumn ?? null,
                columns: columns ?? null,
                method: corrMethod,
                alpha,
              } as Prisma.InputJsonValue,
            },
          });

          summary = out.summary;
          result = out.result;
          chart = out.chart;
          rowsTotal = out.rowsTotal;
          rowsUsed = out.rowsUsed;
          method = out.method;
          caveats = out.caveats;
          break;
        }

        case 'detect_anomaly': {
          const ctx = await this.resolvePinnedVersion(caller.workspaceId, input);
          resolvedDatasetId = ctx.datasetId;
          resolvedVersionId = ctx.versionId;
          const valueColumn =
            typeof input.valueColumn === 'string'
              ? input.valueColumn.trim()
              : '';
          if (!valueColumn) {
            throw new BadRequestException("Field 'valueColumn' is required");
          }
          const timeColumn =
            typeof input.timeColumn === 'string' && input.timeColumn.trim()
              ? input.timeColumn.trim()
              : undefined;
          const labelColumns = Array.isArray(input.labelColumns)
            ? input.labelColumns.map(String)
            : undefined;
          const anomMethod =
            typeof input.method === 'string' &&
            ['auto', 'mad_zscore', 'iqr', 'rolling_zscore'].includes(
              input.method,
            )
              ? (input.method as
                  | 'auto'
                  | 'mad_zscore'
                  | 'iqr'
                  | 'rolling_zscore')
              : 'auto';
          const sensitivity =
            typeof input.sensitivity === 'number'
              ? input.sensitivity
              : undefined;
          const maxAnomalies =
            typeof input.maxAnomalies === 'number' ? input.maxAnomalies : 25;

          const out = await this.pythonClient.runDetectAnomaly({
            workspace_id: caller.workspaceId,
            parquet_path: ctx.parquetPath,
            value_column: valueColumn,
            time_column: timeColumn,
            label_columns: labelColumns,
            method: anomMethod,
            sensitivity,
            max_anomalies: maxAnomalies,
            column_types: ctx.columnTypes,
            column_sub_types: ctx.columnSubTypes,
          });

          await this.prisma.analysis.create({
            data: {
              datasetVersionId: ctx.versionId,
              kind: 'detect_anomaly',
              paramsJson: {
                valueColumn,
                timeColumn: timeColumn ?? null,
                method: anomMethod,
                sensitivity: sensitivity ?? null,
              } as Prisma.InputJsonValue,
            },
          });

          summary = out.summary;
          result = out.result;
          chart = out.chart;
          rowsTotal = out.rowsTotal;
          rowsUsed = out.rowsUsed;
          method = out.method;
          caveats = out.caveats;
          break;
        }

        case 'retail.overview': {
          const ctx = await this.resolvePinnedVersion(caller.workspaceId, input);
          resolvedDatasetId = ctx.datasetId;
          resolvedVersionId = ctx.versionId;
          const mapping =
            input.mapping && typeof input.mapping === 'object'
              ? (input.mapping as BusinessColumnMapping)
              : undefined;
          const section =
            typeof input.section === 'string' ? input.section : 'all';

          const report = await this.pythonClient.runBusinessAnalysis({
            workspace_id: caller.workspaceId,
            parquet_path: ctx.parquetPath,
            column_types: ctx.columnTypes,
            column_sub_types: ctx.columnSubTypes,
            mapping,
          });

          await this.prisma.analysis.create({
            data: {
              datasetVersionId: ctx.versionId,
              kind: `retail.${section}`,
              paramsJson: (mapping ?? {}) as Prisma.InputJsonValue,
            },
          });

          rowsTotal = ctx.rows;
          rowsUsed = report.kpis.totalOrders;
          method = `retail_domain_pack_${section}`;
          summary =
            report.insights[0] ??
            `Phân tích bán lẻ trên ${report.kpis.totalOrders} đơn hàng.`;

          if (section === 'kpis') {
            result = {
              kpis: report.kpis,
              appliedMapping: report.appliedMapping,
              insights: report.insights,
            };
            chart = report.timeRhythm?.chart ?? null;
          } else if (section === 'pareto') {
            result = {
              pareto80Count: report.topProducts?.pareto80Count ?? 0,
              totalProducts: report.topProducts?.totalProducts ?? 0,
              items: report.topProducts?.items ?? [],
            };
            chart =
              report.topProducts?.treemapChart ??
              report.topProducts?.chart ??
              null;
          } else if (section === 'rfm') {
            result = {
              segments: report.customerRfm?.segments ?? [],
              atRiskCustomers: report.customerRfm?.atRiskCustomers ?? [],
            };
            chart = report.customerRfm?.segmentChart ?? null;
          } else {
            result =
              responseMode === 'compact'
                ? {
                    kpis: report.kpis,
                    insights: report.insights,
                    pareto80Count: report.topProducts?.pareto80Count ?? null,
                    topProducts: report.topProducts?.items.slice(0, 8) ?? [],
                    bestWeekday: report.timeRhythm?.bestWeekday ?? null,
                    peakHour: report.timeRhythm?.peakHour ?? null,
                    rfmSegments: report.customerRfm?.segments ?? [],
                    atRiskCount:
                      report.customerRfm?.atRiskCustomers.length ?? 0,
                  }
                : report;
            chart =
              report.topProducts?.chart ??
              report.customerRfm?.segmentChart ??
              null;
          }
          break;
        }

        default:
          throw new NotFoundException(
            `Handler not implemented for '${descriptor.name}'`,
          );
      }

      const durationMs = Date.now() - startMs;
      const sanitizedParams = this.sanitizeParamsForAudit(input);

      await this.prisma.toolAuditLog
        .create({
          data: {
            workspaceId: caller.workspaceId,
            apiKeyId: caller.apiKeyId ?? null,
            userId: caller.userId ?? null,
            callerType: caller.callerType,
            toolName: descriptor.name,
            datasetVersionId: resolvedVersionId,
            status: 'ok',
            durationMs,
            inputSummary: sanitizedParams as Prisma.InputJsonValue,
          },
        })
        .catch(() => undefined);

      return {
        ok: true,
        executionMode: descriptor.executionMode,
        ...(jobId ? { jobId } : {}),
        summary,
        result,
        chart: responseMode === 'full' ? chart : null,
        chartCompact:
          responseMode === 'compact'
            ? ToolsService.toCompactChart(chart)
            : null,
        provenance: {
          tool: descriptor.name,
          datasetId: resolvedDatasetId,
          datasetVersionId: resolvedVersionId,
          params: sanitizedParams,
          rowsTotal,
          rowsUsed,
          method,
          executedAt: new Date().toISOString(),
          durationMs,
        },
        caveats,
      };
    } catch (err) {
      const durationMs = Date.now() - startMs;
      const errMsg = err instanceof Error ? err.message : 'Tool execution error';
      await this.prisma.toolAuditLog
        .create({
          data: {
            workspaceId: caller.workspaceId,
            apiKeyId: caller.apiKeyId ?? null,
            userId: caller.userId ?? null,
            callerType: caller.callerType,
            toolName: descriptor.name,
            datasetVersionId: resolvedVersionId,
            status: 'error',
            durationMs,
            inputSummary: this.sanitizeParamsForAudit(
              input,
            ) as Prisma.InputJsonValue,
            errorMessage: errMsg.slice(0, 400),
          },
        })
        .catch(() => undefined);
      throw err;
    }
  }
}
