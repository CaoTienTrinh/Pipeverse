import {
  ForbiddenException,
  HttpException,
  HttpStatus,
  Injectable,
  NotFoundException,
  UnauthorizedException,
} from '@nestjs/common';
import type {
  ApiKeyItem,
  ApiKeyScope,
  CreateApiKeyResponse,
} from '@pipeverse/contracts';
import * as crypto from 'crypto';
import { PrismaService } from '../prisma/prisma.service';
import { CreateApiKeyDto } from './dto/create-api-key.dto';

export interface VerifiedApiKeyContext {
  id: string;
  workspaceId: string;
  keyPrefix: string;
  scopes: ApiKeyScope[];
  rateLimitPerMin: number;
}

@Injectable()
export class ApiKeysService {
  private readonly minuteCounters = new Map<
    string,
    { windowStartMs: number; count: number }
  >();

  constructor(private readonly prisma: PrismaService) {}

  static hashRawKey(rawKey: string): string {
    return crypto.createHash('sha256').update(rawKey, 'utf8').digest('hex');
  }

  private async resolveWorkspaceForUser(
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

  private mapKeyRecord(record: {
    id: string;
    workspaceId: string;
    name: string;
    keyPrefix: string;
    scopes: string[];
    rateLimitPerMin: number;
    lastUsedAt: Date | null;
    expiresAt: Date | null;
    revokedAt: Date | null;
    createdAt: Date;
  }): ApiKeyItem {
    return {
      id: record.id,
      workspaceId: record.workspaceId,
      name: record.name,
      keyPrefix: record.keyPrefix,
      scopes: record.scopes as ApiKeyScope[],
      rateLimitPerMin: record.rateLimitPerMin,
      lastUsedAt: record.lastUsedAt ? record.lastUsedAt.toISOString() : null,
      expiresAt: record.expiresAt ? record.expiresAt.toISOString() : null,
      revokedAt: record.revokedAt ? record.revokedAt.toISOString() : null,
      createdAt: record.createdAt.toISOString(),
    };
  }

  async listKeys(
    userId: string,
    workspaceId?: string,
  ): Promise<{ workspaceId: string; apiKeys: ApiKeyItem[] }> {
    const resolvedWsId = await this.resolveWorkspaceForUser(userId, workspaceId);
    const rows = await this.prisma.apiKey.findMany({
      where: { workspaceId: resolvedWsId },
      orderBy: { createdAt: 'desc' },
    });
    return {
      workspaceId: resolvedWsId,
      apiKeys: rows.map((r) => this.mapKeyRecord(r)),
    };
  }

  async createKey(
    userId: string,
    dto: CreateApiKeyDto,
  ): Promise<CreateApiKeyResponse> {
    const workspaceId = await this.resolveWorkspaceForUser(
      userId,
      dto.workspaceId,
    );
    const randomHex = crypto.randomBytes(24).toString('hex');
    const rawKey = `pv_live_${randomHex}`;
    const keyPrefix = `pv_live_${randomHex.slice(0, 8)}`;
    const keyHash = ApiKeysService.hashRawKey(rawKey);
    const scopes: ApiKeyScope[] = dto.scopes?.length
      ? dto.scopes
      : ['tools:read', 'tools:write'];
    const rateLimitPerMin = dto.rateLimitPerMin ?? 60;
    const expiresAt = dto.expiresInDays
      ? new Date(Date.now() + dto.expiresInDays * 24 * 60 * 60 * 1000)
      : null;

    const created = await this.prisma.apiKey.create({
      data: {
        workspaceId,
        createdById: userId,
        name: dto.name.trim(),
        keyPrefix,
        keyHash,
        scopes,
        rateLimitPerMin,
        expiresAt,
      },
    });

    return {
      apiKey: this.mapKeyRecord(created),
      rawKey,
    };
  }

  async revokeKey(userId: string, keyId: string): Promise<ApiKeyItem> {
    const memberships = await this.prisma.membership.findMany({
      where: { userId },
      select: { workspaceId: true },
    });
    const workspaceIds = memberships.map((m) => m.workspaceId);

    const existing = await this.prisma.apiKey.findFirst({
      where: { id: keyId, workspaceId: { in: workspaceIds } },
    });
    if (!existing) {
      throw new NotFoundException('API key not found');
    }

    const updated = await this.prisma.apiKey.update({
      where: { id: existing.id },
      data: { revokedAt: existing.revokedAt ?? new Date() },
    });
    return this.mapKeyRecord(updated);
  }

  private enforceRateLimit(keyId: string, limitPerMin: number): void {
    const now = Date.now();
    const bucket = this.minuteCounters.get(keyId);
    if (!bucket || now - bucket.windowStartMs >= 60_000) {
      this.minuteCounters.set(keyId, { windowStartMs: now, count: 1 });
      return;
    }
    if (bucket.count >= limitPerMin) {
      throw new HttpException(
        `API key rate limit exceeded (${limitPerMin} requests/min)`,
        HttpStatus.TOO_MANY_REQUESTS,
      );
    }
    bucket.count += 1;
  }

  async authenticateRawKey(rawKey: string): Promise<VerifiedApiKeyContext> {
    const trimmed = rawKey.trim();
    if (!trimmed.startsWith('pv_live_') || trimmed.length < 24) {
      throw new UnauthorizedException('Malformed Pipeverse API key');
    }

    const keyHash = ApiKeysService.hashRawKey(trimmed);
    const record = await this.prisma.apiKey.findUnique({
      where: { keyHash },
    });
    if (!record) {
      throw new UnauthorizedException('Invalid API key');
    }
    if (record.revokedAt) {
      throw new UnauthorizedException('API key has been revoked');
    }
    if (record.expiresAt && record.expiresAt.getTime() <= Date.now()) {
      throw new UnauthorizedException('API key has expired');
    }

    this.enforceRateLimit(record.id, record.rateLimitPerMin);

    // Best-effort non-blocking lastUsedAt update
    void this.prisma.apiKey
      .update({
        where: { id: record.id },
        data: { lastUsedAt: new Date() },
      })
      .catch(() => undefined);

    return {
      id: record.id,
      workspaceId: record.workspaceId,
      keyPrefix: record.keyPrefix,
      scopes: record.scopes as ApiKeyScope[],
      rateLimitPerMin: record.rateLimitPerMin,
    };
  }
}
