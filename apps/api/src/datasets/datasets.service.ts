import {
  BadRequestException,
  ForbiddenException,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import type {
  CleaningExecutionReport,
  ColumnProfile,
  ColumnSemanticType,
  ColumnSubType,
  DatasetProfile,
  DatasetVersionItem,
} from '@pipeverse/contracts';
import {
  DatasetSource,
  DatasetStatus,
  JobStatus,
  JobType,
  Prisma,
} from '@prisma/client';
import { PrismaService } from '../prisma/prisma.service';
import { PythonClientService } from '../python-client/python-client.service';
import { StorageService } from '../storage/storage.service';
import { RunBusinessAnalysisDto } from './dto/business-analysis.dto';
import { CleanDatasetDto } from './dto/clean-dataset.dto';
import { CreateChartDto } from './dto/create-chart.dto';
import { CreateDatasetDto } from './dto/create-dataset.dto';
import { ImportApiDatasetDto } from './dto/import-api-dataset.dto';
import { UpdateColumnTypeDto } from './dto/update-column-type.dto';

function sanitizeFilename(name: string): string {
  return name.trim().replace(/\s+/g, '_').replace(/[^a-zA-Z0-9._-]/g, '');
}

@Injectable()
export class DatasetsService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly storage: StorageService,
    private readonly pythonClient: PythonClientService,
  ) {}

  private async submitJobOrMarkFailed(
    payload: Parameters<PythonClientService['submitJob']>[0],
    options?: { markDatasetFailedId?: string },
  ) {
    try {
      return await this.pythonClient.submitJob(payload);
    } catch (err) {
      const detail =
        err instanceof Error ? err.message : 'Failed to enqueue job on Python worker';
      await this.prisma.$transaction(async (tx) => {
        await tx.job.update({
          where: { id: payload.job_id },
          data: {
            status: JobStatus.FAILED,
            error: detail.slice(0, 500),
            finishedAt: new Date(),
          },
        });
        if (options?.markDatasetFailedId) {
          await tx.dataset.update({
            where: { id: options.markDatasetFailedId },
            data: { status: DatasetStatus.FAILED },
          });
        }
      });
      throw err;
    }
  }

  private async resolveWorkspaceId(
    userId: string,
    requestedWorkspaceId?: string,
  ): Promise<string> {
    const membership = await this.prisma.membership.findFirst({
      where: {
        userId,
        ...(requestedWorkspaceId ? { workspaceId: requestedWorkspaceId } : {}),
      },
      orderBy: { createdAt: 'asc' },
    });
    if (!membership) {
      throw new ForbiddenException('No workspace access found for user');
    }
    return membership.workspaceId;
  }

  private async getUserWorkspaceIds(userId: string): Promise<string[]> {
    const memberships = await this.prisma.membership.findMany({
      where: { userId },
      select: { workspaceId: true },
    });
    return memberships.map((m) => m.workspaceId);
  }

  async listDatasets(userId: string, workspaceId?: string) {
    const resolvedWsId = await this.resolveWorkspaceId(userId, workspaceId);
    const datasets = await this.prisma.dataset.findMany({
      where: { workspaceId: resolvedWsId },
      include: {
        currentVersion: true,
        versions: {
          orderBy: { createdAt: 'desc' },
          take: 1,
        },
      },
      orderBy: { createdAt: 'desc' },
    });

    return {
      workspaceId: resolvedWsId,
      datasets: datasets.map((d) => {
        const v = d.currentVersion ?? d.versions[0] ?? null;
        return {
          id: d.id,
          workspaceId: d.workspaceId,
          name: d.name,
          description: d.description,
          source: d.source,
          domainPack: d.domainPack,
          status: d.status,
          rows: v?.rows ?? null,
          cols: v?.cols ?? null,
          sizeBytes:
            v?.sizeBytes !== null && v?.sizeBytes !== undefined
              ? Number(v.sizeBytes)
              : null,
          createdAt: d.createdAt,
          updatedAt: d.updatedAt,
        };
      }),
    };
  }

  async createDataset(userId: string, dto: CreateDatasetDto) {
    const workspaceId = await this.resolveWorkspaceId(userId, dto.workspaceId);
    const safeFile = sanitizeFilename(dto.filename) || 'upload.csv';

    const { dataset, version } = await this.prisma.$transaction(async (tx) => {
      const ds = await tx.dataset.create({
        data: {
          workspaceId,
          name: dto.name.trim(),
          description: dto.description?.trim() || null,
          source: DatasetSource.UPLOAD,
          status: DatasetStatus.UPLOADING,
        },
      });

      const ver = await tx.datasetVersion.create({
        data: {
          datasetId: ds.id,
          createdByStep: {
            filename: safeFile,
            sheetName: dto.sheetName?.trim() || null,
            recordsPath: dto.recordsPath?.trim() || null,
          } as Prisma.InputJsonValue,
        },
      });

      const rawPath = this.storage.buildWorkspaceKey(
        workspaceId,
        'raw',
        ds.id,
        `${ver.id}_${safeFile}`,
      );
      const updatedVer = await tx.datasetVersion.update({
        where: { id: ver.id },
        data: { rawPath },
      });

      return { dataset: ds, version: updatedVer };
    });

    const uploadUrl = await this.storage.createPresignedUploadUrl(
      version.rawPath!,
      dto.contentType || 'application/octet-stream',
    );

    return {
      dataset: {
        id: dataset.id,
        workspaceId: dataset.workspaceId,
        name: dataset.name,
        status: dataset.status,
      },
      version: {
        id: version.id,
        rawPath: version.rawPath,
      },
      uploadUrl,
      storageDriver: this.storage.getDriver(),
    };
  }

  async completeUpload(userId: string, datasetId: string) {
    const workspaceIds = await this.getUserWorkspaceIds(userId);
    const dataset = await this.prisma.dataset.findFirst({
      where: { id: datasetId, workspaceId: { in: workspaceIds } },
      include: {
        versions: { orderBy: { createdAt: 'desc' }, take: 1 },
      },
    });
    if (!dataset) {
      throw new NotFoundException('Dataset not found');
    }

    const version = dataset.versions[0];
    if (!version || !version.rawPath) {
      throw new BadRequestException('Dataset version has no raw upload path');
    }

    const stepMeta = (version.createdByStep ?? {}) as {
      filename?: string;
      sheetName?: string | null;
      recordsPath?: string | null;
    };

    const parquetPath = this.storage.buildWorkspaceKey(
      dataset.workspaceId,
      'parquet',
      dataset.id,
      `${version.id}.parquet`,
    );
    const profilePath = this.storage.buildWorkspaceKey(
      dataset.workspaceId,
      'profiles',
      dataset.id,
      `${version.id}.profile.json`,
    );

    const jobParams = {
      source_type: 'file',
      raw_path: version.rawPath,
      filename: stepMeta.filename ?? version.rawPath.split('/').pop(),
      sheet_name: stepMeta.sheetName ?? null,
      records_path: stepMeta.recordsPath ?? null,
      parquet_path: parquetPath,
      profile_path: profilePath,
    };

    const job = await this.prisma.$transaction(async (tx) => {
      await tx.dataset.update({
        where: { id: dataset.id },
        data: { status: DatasetStatus.PROCESSING },
      });

      return tx.job.create({
        data: {
          workspaceId: dataset.workspaceId,
          datasetVersionId: version.id,
          type: JobType.INGEST,
          status: JobStatus.QUEUED,
          inputJson: jobParams as Prisma.InputJsonValue,
          startedAt: new Date(),
        },
      });
    });

    const accepted = await this.submitJobOrMarkFailed(
      {
        job_id: job.id,
        workspace_id: dataset.workspaceId,
        dataset_version_id: version.id,
        type: 'ingest',
        params: jobParams,
      },
      { markDatasetFailedId: dataset.id },
    );

    return {
      datasetId: dataset.id,
      versionId: version.id,
      jobId: job.id,
      status: DatasetStatus.PROCESSING,
      python: accepted,
    };
  }

  async importApiDataset(userId: string, dto: ImportApiDatasetDto) {
    const workspaceId = await this.resolveWorkspaceId(userId, dto.workspaceId);
    const method = dto.method ?? 'GET';
    const recordsPath = dto.recordsPath?.trim() || null;

    // Build transient headers for Python worker (NEVER persisted into Postgres)
    const transientHeaders: Record<string, string> = {};
    if (dto.headers) {
      for (const [k, v] of Object.entries(dto.headers)) {
        if (typeof v === 'string' && k.trim()) {
          transientHeaders[k.trim()] = v;
        }
      }
    }
    if (dto.bearerToken?.trim()) {
      transientHeaders.Authorization = `Bearer ${dto.bearerToken.trim()}`;
    }

    const { dataset, version, job, parquetPath, profilePath } =
      await this.prisma.$transaction(async (tx) => {
        const ds = await tx.dataset.create({
          data: {
            workspaceId,
            name: dto.name.trim(),
            description: dto.description?.trim() || null,
            source: DatasetSource.API,
            status: DatasetStatus.PROCESSING,
          },
        });

        const ver = await tx.datasetVersion.create({
          data: {
            datasetId: ds.id,
            createdByStep: {
              sourceType: 'api',
              apiUrl: dto.url.trim(),
              method,
              recordsPath,
            } as Prisma.InputJsonValue,
          },
        });

        const pPath = this.storage.buildWorkspaceKey(
          workspaceId,
          'parquet',
          ds.id,
          `${ver.id}.parquet`,
        );
        const profPath = this.storage.buildWorkspaceKey(
          workspaceId,
          'profiles',
          ds.id,
          `${ver.id}.profile.json`,
        );

        const createdJob = await tx.job.create({
          data: {
            workspaceId,
            datasetVersionId: ver.id,
            type: JobType.INGEST,
            status: JobStatus.QUEUED,
            inputJson: {
              source_type: 'api',
              api_url: dto.url.trim(),
              api_method: method,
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

    const accepted = await this.submitJobOrMarkFailed(
      {
        job_id: job.id,
        workspace_id: workspaceId,
        dataset_version_id: version.id,
        type: 'ingest',
        params: {
          source_type: 'api',
          api_url: dto.url.trim(),
          api_method: method,
          api_headers: transientHeaders,
          records_path: recordsPath,
          parquet_path: parquetPath,
          profile_path: profilePath,
        },
      },
      { markDatasetFailedId: dataset.id },
    );

    return {
      datasetId: dataset.id,
      versionId: version.id,
      jobId: job.id,
      status: DatasetStatus.PROCESSING,
      python: accepted,
    };
  }

  async getOverview(userId: string, datasetId: string) {
    const workspaceIds = await this.getUserWorkspaceIds(userId);
    const dataset = await this.prisma.dataset.findFirst({
      where: { id: datasetId, workspaceId: { in: workspaceIds } },
      include: {
        currentVersion: {
          include: { columns: { orderBy: { position: 'asc' } } },
        },
        versions: {
          orderBy: { createdAt: 'desc' },
          take: 1,
          include: { columns: { orderBy: { position: 'asc' } } },
        },
      },
    });
    if (!dataset) {
      throw new NotFoundException('Dataset not found');
    }

    const version = dataset.currentVersion ?? dataset.versions[0] ?? null;
    const profile = version?.profilePath
      ? await this.storage.readJson<DatasetProfile>(version.profilePath)
      : null;

    return {
      dataset: {
        id: dataset.id,
        workspaceId: dataset.workspaceId,
        name: dataset.name,
        description: dataset.description,
        source: dataset.source,
        domainPack: dataset.domainPack,
        status: dataset.status,
        createdAt: dataset.createdAt,
        updatedAt: dataset.updatedAt,
      },
      version: version
        ? {
            id: version.id,
            rows: version.rows,
            cols: version.cols,
            sizeBytes:
              version.sizeBytes !== null && version.sizeBytes !== undefined
                ? Number(version.sizeBytes)
                : null,
            parquetPath: version.parquetPath,
            profilePath: version.profilePath,
            createdAt: version.createdAt,
          }
        : null,
      columns: (version?.columns ?? []).map((c) => {
        const stats = c.statsJson as ColumnProfile | null;
        const inferredSub =
          (c.inferredSubType as ColumnSubType | null) ?? stats?.sub_type ?? null;
        const userSub = (c.userSubType as ColumnSubType | null) ?? null;
        return {
          id: c.id,
          name: c.name,
          position: c.position,
          inferredType: c.inferredType,
          userType: c.userType,
          effectiveType: c.userType ?? c.inferredType,
          inferredSubType: inferredSub,
          userSubType: userSub,
          effectiveSubType: userSub ?? inferredSub,
          unit: stats?.unit ?? null,
          stats,
        };
      }),
      profile,
    };
  }

  async updateColumnType(
    userId: string,
    datasetId: string,
    columnName: string,
    dto: UpdateColumnTypeDto,
  ) {
    if (!dto.userType && !dto.userSubType) {
      throw new BadRequestException('Provide userType or userSubType to update');
    }

    const workspaceIds = await this.getUserWorkspaceIds(userId);
    const dataset = await this.prisma.dataset.findFirst({
      where: { id: datasetId, workspaceId: { in: workspaceIds } },
      select: { id: true, currentVersionId: true },
    });
    if (!dataset || !dataset.currentVersionId) {
      throw new NotFoundException('Dataset or active version not found');
    }

    const existing = await this.prisma.column.findUnique({
      where: {
        versionId_name: {
          versionId: dataset.currentVersionId,
          name: columnName,
        },
      },
    });
    if (!existing) {
      throw new NotFoundException(`Column '${columnName}' not found`);
    }

    const updated = await this.prisma.column.update({
      where: { id: existing.id },
      data: {
        ...(dto.userType ? { userType: dto.userType } : {}),
        ...(dto.userSubType ? { userSubType: dto.userSubType } : {}),
      },
    });

    return {
      id: updated.id,
      name: updated.name,
      inferredType: updated.inferredType,
      userType: updated.userType,
      effectiveType: updated.userType ?? updated.inferredType,
      inferredSubType: updated.inferredSubType,
      userSubType: updated.userSubType,
      effectiveSubType: updated.userSubType ?? updated.inferredSubType,
    };
  }

  async getPreview(userId: string, datasetId: string, page = 1, limit = 20) {
    const workspaceIds = await this.getUserWorkspaceIds(userId);
    const dataset = await this.prisma.dataset.findFirst({
      where: { id: datasetId, workspaceId: { in: workspaceIds } },
      include: { currentVersion: true },
    });
    if (!dataset || !dataset.currentVersion?.parquetPath) {
      throw new NotFoundException('Dataset is not ready for preview');
    }

    const safePage = Math.max(1, Math.floor(page));
    const safeLimit = Math.min(100, Math.max(1, Math.floor(limit)));

    return this.pythonClient.queryPreview({
      workspace_id: dataset.workspaceId,
      parquet_path: dataset.currentVersion.parquetPath,
      page: safePage,
      limit: safeLimit,
    });
  }

  async buildChart(userId: string, datasetId: string, dto: CreateChartDto) {
    const workspaceIds = await this.getUserWorkspaceIds(userId);
    const dataset = await this.prisma.dataset.findFirst({
      where: { id: datasetId, workspaceId: { in: workspaceIds } },
      include: {
        currentVersion: {
          include: { columns: true },
        },
      },
    });
    if (!dataset || !dataset.currentVersion?.parquetPath) {
      throw new NotFoundException('Dataset is not ready for charting');
    }

    const columnTypes: Record<string, ColumnSemanticType> = {};
    const columnSubTypes: Record<string, ColumnSubType> = {};
    for (const col of dataset.currentVersion.columns) {
      columnTypes[col.name] = (col.userType ??
        col.inferredType) as ColumnSemanticType;
      const stats = col.statsJson as ColumnProfile | null;
      const sub = col.userSubType ?? col.inferredSubType ?? stats?.sub_type;
      if (sub) {
        columnSubTypes[col.name] = sub as ColumnSubType;
      }
    }

    return this.pythonClient.generateChart({
      workspace_id: dataset.workspaceId,
      parquet_path: dataset.currentVersion.parquetPath,
      kind: dto.kind ?? 'auto',
      columns: dto.columns,
      column_types: columnTypes,
      column_sub_types: columnSubTypes,
      filters: dto.filters ?? [],
      options: dto.options,
    });
  }

  async runBusinessAnalysis(
    userId: string,
    datasetId: string,
    dto: RunBusinessAnalysisDto,
  ) {
    const workspaceIds = await this.getUserWorkspaceIds(userId);
    const dataset = await this.prisma.dataset.findFirst({
      where: { id: datasetId, workspaceId: { in: workspaceIds } },
      include: {
        currentVersion: {
          include: { columns: true },
        },
      },
    });
    if (!dataset || !dataset.currentVersion?.parquetPath) {
      throw new NotFoundException('Dataset is not ready for business analysis');
    }

    const columnTypes: Record<string, ColumnSemanticType> = {};
    const columnSubTypes: Record<string, ColumnSubType> = {};
    for (const col of dataset.currentVersion.columns) {
      columnTypes[col.name] = (col.userType ??
        col.inferredType) as ColumnSemanticType;
      const stats = col.statsJson as ColumnProfile | null;
      const sub = col.userSubType ?? col.inferredSubType ?? stats?.sub_type;
      if (sub) {
        columnSubTypes[col.name] = sub as ColumnSubType;
      }
    }

    const report = await this.pythonClient.runBusinessAnalysis({
      workspace_id: dataset.workspaceId,
      parquet_path: dataset.currentVersion.parquetPath,
      column_types: columnTypes,
      column_sub_types: columnSubTypes,
      mapping: dto.mapping,
    });

    const saved = await this.prisma.analysis.create({
      data: {
        datasetVersionId: dataset.currentVersion.id,
        kind: 'business_retail_overview',
        paramsJson: (dto.mapping ?? {}) as Prisma.InputJsonValue,
      },
    });

    return {
      ...report,
      analysisId: saved.id,
    };
  }

  async cleanDataset(userId: string, datasetId: string, dto: CleanDatasetDto) {
    const workspaceIds = await this.getUserWorkspaceIds(userId);
    const dataset = await this.prisma.dataset.findFirst({
      where: { id: datasetId, workspaceId: { in: workspaceIds } },
      include: { currentVersion: true },
    });
    if (!dataset || !dataset.currentVersion?.parquetPath) {
      throw new BadRequestException('Dataset has no ready version to clean');
    }

    const parentVersion = dataset.currentVersion;
    const stepDraft = {
      steps: dto.steps,
      note: dto.note?.trim() || null,
    };

    const { newVersion, job } = await this.prisma.$transaction(async (tx) => {
      const ver = await tx.datasetVersion.create({
        data: {
          datasetId: dataset.id,
          parentVersionId: parentVersion.id,
          createdByStep: stepDraft as unknown as Prisma.InputJsonValue,
        },
      });

      const targetParquetPath = this.storage.buildWorkspaceKey(
        dataset.workspaceId,
        'parquet',
        dataset.id,
        `${ver.id}.parquet`,
      );
      const targetProfilePath = this.storage.buildWorkspaceKey(
        dataset.workspaceId,
        'profiles',
        dataset.id,
        `${ver.id}.profile.json`,
      );

      const createdJob = await tx.job.create({
        data: {
          workspaceId: dataset.workspaceId,
          datasetVersionId: ver.id,
          type: JobType.CLEAN,
          status: JobStatus.QUEUED,
          inputJson: {
            source_parquet_path: parentVersion.parquetPath,
            target_parquet_path: targetParquetPath,
            target_profile_path: targetProfilePath,
            steps: dto.steps,
            note: stepDraft.note,
          } as unknown as Prisma.InputJsonValue,
          startedAt: new Date(),
        },
      });

      return {
        newVersion: { ...ver, targetParquetPath, targetProfilePath },
        job: createdJob,
      };
    });

    const accepted = await this.submitJobOrMarkFailed({
      job_id: job.id,
      workspace_id: dataset.workspaceId,
      dataset_version_id: newVersion.id,
      type: 'clean',
      params: {
        source_parquet_path: parentVersion.parquetPath,
        target_parquet_path: newVersion.targetParquetPath,
        target_profile_path: newVersion.targetProfilePath,
        steps: dto.steps,
        note: stepDraft.note,
      },
    });

    return {
      datasetId: dataset.id,
      parentVersionId: parentVersion.id,
      versionId: newVersion.id,
      jobId: job.id,
      python: accepted,
    };
  }

  async listVersions(
    userId: string,
    datasetId: string,
  ): Promise<{
    currentVersionId: string | null;
    versions: DatasetVersionItem[];
  }> {
    const workspaceIds = await this.getUserWorkspaceIds(userId);
    const dataset = await this.prisma.dataset.findFirst({
      where: { id: datasetId, workspaceId: { in: workspaceIds } },
      select: { id: true, currentVersionId: true },
    });
    if (!dataset) {
      throw new NotFoundException('Dataset not found');
    }

    const versionsAsc = await this.prisma.datasetVersion.findMany({
      where: {
        datasetId: dataset.id,
        parquetPath: { not: null },
      },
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

    return {
      currentVersionId: dataset.currentVersionId,
      versions: mapped,
    };
  }

  async activateVersion(userId: string, datasetId: string, versionId: string) {
    const workspaceIds = await this.getUserWorkspaceIds(userId);
    const dataset = await this.prisma.dataset.findFirst({
      where: { id: datasetId, workspaceId: { in: workspaceIds } },
      select: { id: true },
    });
    if (!dataset) {
      throw new NotFoundException('Dataset not found');
    }

    const targetVersion = await this.prisma.datasetVersion.findFirst({
      where: {
        id: versionId,
        datasetId: dataset.id,
        parquetPath: { not: null },
      },
    });
    if (!targetVersion) {
      throw new NotFoundException('Ready dataset version not found');
    }

    await this.prisma.dataset.update({
      where: { id: dataset.id },
      data: {
        currentVersionId: targetVersion.id,
        status: DatasetStatus.READY,
      },
    });

    return {
      datasetId: dataset.id,
      currentVersionId: targetVersion.id,
      rows: targetVersion.rows,
      cols: targetVersion.cols,
    };
  }
}
