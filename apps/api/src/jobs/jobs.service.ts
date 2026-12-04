import { Injectable, MessageEvent, NotFoundException } from '@nestjs/common';
import type { ColumnProfile, JobCallbackPayload } from '@pipeverse/contracts';
import { DatasetStatus, JobStatus, JobType, Prisma } from '@prisma/client';
import { Observable, Subject, filter, map, startWith } from 'rxjs';
import { PrismaService } from '../prisma/prisma.service';
import { PythonClientService } from '../python-client/python-client.service';

interface JobEventRecord {
  jobId: string;
  status: JobStatus;
  resultPath?: string | null;
  error?: string | null;
  timestamp: string;
}

@Injectable()
export class JobsService {
  private readonly eventStream = new Subject<JobEventRecord>();

  constructor(
    private readonly prisma: PrismaService,
    private readonly pythonClient: PythonClientService,
  ) {}

  async createAndDispatchPingJob(workspaceId: string, message = 'phase1-smoke') {
    const job = await this.prisma.job.create({
      data: {
        workspaceId,
        type: JobType.PING,
        status: JobStatus.QUEUED,
        inputJson: { message },
        startedAt: new Date(),
      },
    });

    const accepted = await this.pythonClient.submitJob({
      job_id: job.id,
      workspace_id: workspaceId,
      type: 'ping',
      params: { message },
    });

    return { job, python: accepted };
  }

  async getJob(jobId: string, workspaceIds: string[]) {
    const job = await this.prisma.job.findFirst({
      where: {
        id: jobId,
        workspaceId: { in: workspaceIds },
      },
    });
    if (!job) {
      throw new NotFoundException('Job not found');
    }
    return job;
  }

  async handleInternalCallback(jobId: string, payload: JobCallbackPayload) {
    const existing = await this.prisma.job.findFirst({
      where: { id: jobId, workspaceId: payload.workspace_id },
      include: { datasetVersion: true },
    });
    if (!existing) {
      throw new NotFoundException(`Job ${jobId} not found in workspace ${payload.workspace_id}`);
    }

    const nextStatus =
      payload.status === 'completed' ? JobStatus.COMPLETED : JobStatus.FAILED;

    const updated = await this.prisma.$transaction(async (tx) => {
      const updatedJob = await tx.job.update({
        where: { id: jobId },
        data: {
          status: nextStatus,
          resultPath: payload.result_path ?? existing.resultPath,
          error: payload.error ?? null,
          finishedAt: new Date(),
        },
      });

      const isVersionedDataJob =
        (existing.type === JobType.INGEST || existing.type === JobType.CLEAN) &&
        Boolean(existing.datasetVersion);

      if (isVersionedDataJob && existing.datasetVersion) {
        const versionId = existing.datasetVersion.id;
        const datasetId = existing.datasetVersion.datasetId;
        const parentVersionId = existing.datasetVersion.parentVersionId;

        if (nextStatus === JobStatus.COMPLETED && payload.metadata) {
          const meta = payload.metadata as {
            parquet_path?: string;
            profile_path?: string;
            rows?: number;
            cols?: number;
            size_bytes?: number;
            suggested_pack?: string | null;
            columns?: ColumnProfile[];
            cleaning_report?: Record<string, unknown>;
          };

          // Preserve userType and userSubType overrides from parent version
          const inheritedUserTypes = new Map<string, string>();
          const inheritedUserSubTypes = new Map<string, string>();
          if (parentVersionId) {
            const parentCols = await tx.column.findMany({
              where: { versionId: parentVersionId },
              select: { name: true, userType: true, userSubType: true },
            });
            for (const pc of parentCols) {
              if (pc.userType) {
                inheritedUserTypes.set(pc.name, pc.userType);
              }
              if (pc.userSubType) {
                inheritedUserSubTypes.set(pc.name, pc.userSubType);
              }
            }
          }

          await tx.datasetVersion.update({
            where: { id: versionId },
            data: {
              parquetPath: meta.parquet_path ?? existing.datasetVersion.parquetPath,
              profilePath:
                meta.profile_path ??
                payload.result_path ??
                existing.datasetVersion.profilePath,
              rows: typeof meta.rows === 'number' ? meta.rows : null,
              cols: typeof meta.cols === 'number' ? meta.cols : null,
              sizeBytes:
                typeof meta.size_bytes === 'number' ? BigInt(meta.size_bytes) : null,
              ...(meta.cleaning_report
                ? {
                    createdByStep: meta.cleaning_report as Prisma.InputJsonValue,
                  }
                : {}),
            },
          });

          if (Array.isArray(meta.columns)) {
            await tx.column.deleteMany({ where: { versionId } });
            if (meta.columns.length > 0) {
              await tx.column.createMany({
                data: meta.columns.map((col, idx) => ({
                  versionId,
                  name: col.name,
                  position: idx,
                  inferredType: col.type,
                  userType: inheritedUserTypes.get(col.name) ?? null,
                  inferredSubType: col.sub_type ?? null,
                  userSubType: inheritedUserSubTypes.get(col.name) ?? null,
                  statsJson: col as unknown as Prisma.InputJsonValue,
                })),
              });
            }
          }

          await tx.dataset.update({
            where: { id: datasetId },
            data: {
              status: DatasetStatus.READY,
              currentVersionId: versionId,
              domainPack: meta.suggested_pack ?? undefined,
            },
          });
        } else if (nextStatus === JobStatus.FAILED && existing.type === JobType.INGEST) {
          // Only mark Dataset FAILED if initial ingest failed; failed CLEAN keeps active version intact
          await tx.dataset.update({
            where: { id: datasetId },
            data: { status: DatasetStatus.FAILED },
          });
        }
      }

      return updatedJob;
    });

    this.eventStream.next({
      jobId: updated.id,
      status: updated.status,
      resultPath: updated.resultPath,
      error: updated.error,
      timestamp: new Date().toISOString(),
    });

    return { ok: true, jobId: updated.id, status: updated.status };
  }

  streamJobEvents(jobId: string): Observable<MessageEvent> {
    return this.eventStream.asObservable().pipe(
      filter((event) => event.jobId === jobId),
      map((event): MessageEvent => ({ data: event })),
      startWith({
        data: {
          jobId,
          status: 'subscribed',
          timestamp: new Date().toISOString(),
        },
      }),
    );
  }
}
