import {
  CanActivate,
  ExecutionContext,
  ForbiddenException,
  Injectable,
  UnauthorizedException,
} from '@nestjs/common';
import { JwtService } from '@nestjs/jwt';
import type { ApiKeyScope, ToolCallerType } from '@pipeverse/contracts';
import type { Request } from 'express';
import { ApiKeysService } from '../../api-keys/api-keys.service';
import type { AuthenticatedUser } from '../../auth/jwt-auth.guard';
import { PrismaService } from '../../prisma/prisma.service';

export interface WorkspaceCaller {
  workspaceId: string;
  userId?: string;
  apiKeyId?: string;
  apiKeyPrefix?: string;
  scopes: ApiKeyScope[];
  callerType: ToolCallerType;
}

export type WorkspaceCallerRequest = Request & { caller: WorkspaceCaller };

@Injectable()
export class WorkspaceCallerGuard implements CanActivate {
  constructor(
    private readonly jwtService: JwtService,
    private readonly apiKeysService: ApiKeysService,
    private readonly prisma: PrismaService,
  ) {}

  async canActivate(context: ExecutionContext): Promise<boolean> {
    const request = context.switchToHttp().getRequest<WorkspaceCallerRequest>();
    const xApiKey = request.header('x-api-key')?.trim();
    const authHeader = request.header('authorization')?.trim();

    const bearerToken =
      authHeader && authHeader.toLowerCase().startsWith('bearer ')
        ? authHeader.slice(7).trim()
        : undefined;

    const rawApiKey =
      xApiKey ||
      (bearerToken && bearerToken.startsWith('pv_live_')
        ? bearerToken
        : undefined);

    const isMcpEndpoint = (request.originalUrl || request.url || '').includes(
      '/v1/mcp',
    );

    if (rawApiKey) {
      const verified = await this.apiKeysService.authenticateRawKey(rawApiKey);
      request.caller = {
        workspaceId: verified.workspaceId,
        apiKeyId: verified.id,
        apiKeyPrefix: verified.keyPrefix,
        scopes: verified.scopes,
        callerType: isMcpEndpoint ? 'mcp_agent' : 'b2b_api_key',
      };
      return true;
    }

    if (!bearerToken) {
      throw new UnauthorizedException(
        'Missing authentication: provide Bearer JWT or X-API-Key (pv_live_...)',
      );
    }

    let userPayload: AuthenticatedUser;
    try {
      userPayload =
        await this.jwtService.verifyAsync<AuthenticatedUser>(bearerToken);
    } catch {
      throw new UnauthorizedException('Invalid or expired access token');
    }

    const requestedWs =
      request.header('x-workspace-id')?.trim() ||
      (typeof request.query?.workspaceId === 'string'
        ? request.query.workspaceId.trim()
        : undefined);

    const membership = await this.prisma.membership.findFirst({
      where: {
        userId: userPayload.sub,
        ...(requestedWs ? { workspaceId: requestedWs } : {}),
      },
      orderBy: { createdAt: 'asc' },
    });
    if (!membership) {
      throw new ForbiddenException('No workspace access found for user');
    }

    request.caller = {
      workspaceId: membership.workspaceId,
      userId: userPayload.sub,
      scopes: ['tools:read', 'tools:write'],
      callerType: isMcpEndpoint ? 'mcp_agent' : 'ui_jwt',
    };
    return true;
  }
}
