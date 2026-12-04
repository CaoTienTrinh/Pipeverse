import { Injectable, Logger, NotFoundException } from '@nestjs/common';
import type {
  CatalogCategory,
  CatalogColumnDictionaryItem,
  CatalogDatasetItem,
  CatalogUpdateFrequency,
  DatasetKind,
  ImportCatalogDatasetResponse,
} from '@pipeverse/contracts';
import { DatasetSource, DatasetStatus, Prisma } from '@prisma/client';
import { PrismaService } from '../prisma/prisma.service';
import { PythonClientService } from '../python-client/python-client.service';
import { StorageService } from '../storage/storage.service';

@Injectable()
export class CatalogService {
  private readonly logger = new Logger(CatalogService.name);
  private lastSyncedAt = 0;

  constructor(
    private readonly prisma: PrismaService,
    private readonly pythonClient: PythonClientService,
    private readonly storage: StorageService,
  ) {}

  private mapDbRow(row: {
    slug: string;
    name: string;
    category: string;
    domain: string;
    datasetKind: string;
    summary: string | null;
    description: string | null;
    sourceName: string;
    sourceUrl: string | null;
    license: string;
    updateFrequency: string;
    coverageTemporal: string | null;
    coverageGeo: string | null;
    rows: number;
    cols: number;
    tags: string[];
    recommendedTools: string[];
    columnDictionary: Prisma.JsonValue;
    updatedAt: Date;
  }): CatalogDatasetItem {
    return {
      slug: row.slug,
      name: row.name,
      category: row.category as CatalogCategory,
      domain: row.domain,
      datasetKind: row.datasetKind as DatasetKind,
      summary: row.summary ?? '',
      description: row.description ?? '',
      sourceName: row.sourceName,
      sourceUrl: row.sourceUrl,
      license: row.license,
      updateFrequency: row.updateFrequency as CatalogUpdateFrequency,
      coverageTemporal: row.coverageTemporal,
      coverageGeo: row.coverageGeo,
      rows: row.rows,
      cols: row.cols,
      lastUpdatedAt: row.updatedAt.toISOString(),
      tags: row.tags,
      recommendedTools: row.recommendedTools,
      columnDictionary: Array.isArray(row.columnDictionary)
        ? (row.columnDictionary as unknown as CatalogColumnDictionaryItem[])
        : [],
    };
  }

  async ensureSynced(): Promise<void> {
    if (Date.now() - this.lastSyncedAt < 5 * 60_000) {
      return;
    }
    try {
      const { items } = await this.pythonClient.listCatalogItems();
      for (const item of items) {
        await this.prisma.catalogSource.upsert({
          where: { slug: item.slug },
          create: {
            slug: item.slug,
            name: item.name,
            category: item.category,
            domain: item.domain,
            datasetKind: item.datasetKind,
            summary: item.summary,
            description: item.description,
            sourceName: item.sourceName,
            sourceUrl: item.sourceUrl ?? null,
            license: item.license,
            updateFrequency: item.updateFrequency,
            coverageTemporal: item.coverageTemporal ?? null,
            coverageGeo: item.coverageGeo ?? null,
            rows: item.rows,
            cols: item.cols,
            tags: item.tags,
            recommendedTools: item.recommendedTools,
            columnDictionary:
              item.columnDictionary as unknown as Prisma.InputJsonValue,
            lastRun: new Date(item.lastUpdatedAt),
          },
          update: {
            name: item.name,
            category: item.category,
            domain: item.domain,
            datasetKind: item.datasetKind,
            summary: item.summary,
            description: item.description,
            sourceName: item.sourceName,
            sourceUrl: item.sourceUrl ?? null,
            license: item.license,
            updateFrequency: item.updateFrequency,
            coverageTemporal: item.coverageTemporal ?? null,
            coverageGeo: item.coverageGeo ?? null,
            rows: item.rows,
            cols: item.cols,
            tags: item.tags,
            recommendedTools: item.recommendedTools,
            columnDictionary:
              item.columnDictionary as unknown as Prisma.InputJsonValue,
          },
        });
      }
      this.lastSyncedAt = Date.now();
    } catch (err) {
      this.logger.warn(
        `Catalog sync from Python deferred: ${
          err instanceof Error ? err.message : 'unreachable'
        }`,
      );
    }
  }

  async listCatalog(filters?: {
    q?: string;
    category?: string;
    domain?: string;
    datasetKind?: string;
  }): Promise<{ total: number; items: CatalogDatasetItem[] }> {
    await this.ensureSynced();

    const q = filters?.q?.trim();
    const rows = await this.prisma.catalogSource.findMany({
      where: {
        ...(filters?.category ? { category: filters.category } : {}),
        ...(filters?.domain ? { domain: filters.domain } : {}),
        ...(filters?.datasetKind ? { datasetKind: filters.datasetKind } : {}),
        ...(q
          ? {
              OR: [
                { name: { contains: q, mode: 'insensitive' } },
                { summary: { contains: q, mode: 'insensitive' } },
                { description: { contains: q, mode: 'insensitive' } },
                { slug: { contains: q, mode: 'insensitive' } },
                { tags: { has: q.toLowerCase() } },
              ],
            }
          : {}),
      },
      orderBy: { createdAt: 'asc' },
    });

    const items = rows.map((r) => this.mapDbRow(r));
    return {
      total: items.length,
      items,
    };
  }

  async getCatalogItem(slug: string): Promise<{
    item: CatalogDatasetItem;
    sampleRows: Array<Record<string, unknown>>;
  }> {
    await this.ensureSynced();
    try {
      return await this.pythonClient.getCatalogItemDetail(slug);
    } catch {
      const row = await this.prisma.catalogSource.findUnique({
        where: { slug },
      });
      if (!row) {
        throw new NotFoundException(`Catalog dataset '${slug}' not found`);
      }
      return {
        item: this.mapDbRow(row),
        sampleRows: [],
      };
    }
  }

  async importToWorkspace(
    workspaceId: string,
    slug: string,
    customName?: string,
  ): Promise<ImportCatalogDatasetResponse> {
    await this.ensureSynced();
    const catalogRow = await this.prisma.catalogSource.findUnique({
      where: { slug },
    });
    if (!catalogRow) {
      throw new NotFoundException(`Catalog dataset '${slug}' not found`);
    }

    const { dataset, version, parquetPath, profilePath } =
      await this.prisma.$transaction(async (tx) => {
        const ds = await tx.dataset.create({
          data: {
            workspaceId,
            name: customName?.trim() || catalogRow.name,
            description: catalogRow.summary ?? catalogRow.description ?? null,
            source: DatasetSource.CATALOG,
            catalogSlug: catalogRow.slug,
            status: DatasetStatus.PROCESSING,
          },
        });

        const ver = await tx.datasetVersion.create({
          data: {
            datasetId: ds.id,
            createdByStep: {
              sourceType: 'catalog',
              catalogSlug: catalogRow.slug,
              license: catalogRow.license,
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

        return {
          dataset: ds,
          version: ver,
          parquetPath: pPath,
          profilePath: profPath,
        };
      });

    try {
      const materialized = await this.pythonClient.materializeCatalogDataset({
        workspace_id: workspaceId,
        slug: catalogRow.slug,
        parquet_path: parquetPath,
        profile_path: profilePath,
      });

      const topPack = materialized.profile.suggested_packs?.[0]?.pack ?? null;

      await this.prisma.$transaction(async (tx) => {
        await tx.datasetVersion.update({
          where: { id: version.id },
          data: {
            parquetPath,
            profilePath,
            rows: materialized.rows,
            cols: materialized.cols,
            sizeBytes: BigInt(materialized.size_bytes),
          },
        });

        if (materialized.profile.columns.length > 0) {
          await tx.column.createMany({
            data: materialized.profile.columns.map((col, idx) => ({
              versionId: version.id,
              name: col.name,
              position: idx,
              inferredType: col.type,
              inferredSubType: col.sub_type ?? null,
              statsJson: col as unknown as Prisma.InputJsonValue,
            })),
          });
        }

        await tx.dataset.update({
          where: { id: dataset.id },
          data: {
            status: DatasetStatus.READY,
            currentVersionId: version.id,
            domainPack: topPack,
          },
        });
      });

      return {
        datasetId: dataset.id,
        datasetVersionId: version.id,
        slug: catalogRow.slug,
        name: dataset.name,
        rows: materialized.rows,
        cols: materialized.cols,
        sizeBytes: materialized.size_bytes,
      };
    } catch (err) {
      await this.prisma.dataset
        .update({
          where: { id: dataset.id },
          data: { status: DatasetStatus.FAILED },
        })
        .catch(() => undefined);
      throw err;
    }
  }
}
