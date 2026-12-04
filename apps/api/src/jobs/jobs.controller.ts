import {
  Body,
  Controller,
  Get,
  MessageEvent,
  Param,
  Post,
  Req,
  Sse,
  UseGuards,
} from '@nestjs/common';
import { ApiBearerAuth, ApiTags } from '@nestjs/swagger';
import type { JobCallbackPayload } from '@pipeverse/contracts';
import { Observable } from 'rxjs';
import { AuthenticatedRequest, JwtAuthGuard } from '../auth/jwt-auth.guard';
import { InternalSignatureGuard } from '../common/security/internal-signature.guard';
import { PrismaService } from '../prisma/prisma.service';
import { JobsService } from './jobs.service';

@ApiTags('jobs')
@Controller()
export class JobsController {
  constructor(
    private readonly jobsService: JobsService,
    private readonly prisma: PrismaService,
  ) {}

  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard)
  @Post('jobs/ping')
  async createPingJob(
    @Req() req: AuthenticatedRequest,
    @Body() body: { workspaceId?: string; message?: string },
  ) {
    const membership = await this.prisma.membership.findFirst({
      where: {
        userId: req.user.sub,
        ...(body.workspaceId ? { workspaceId: body.workspaceId } : {}),
      },
      orderBy: { createdAt: 'asc' },
    });
    if (!membership) {
      throw new Error('No workspace membership found for user');
    }
    return this.jobsService.createAndDispatchPingJob(
      membership.workspaceId,
      body.message ?? 'phase1-ping',
    );
  }

  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard)
  @Get('jobs/:id')
  async getJob(@Req() req: AuthenticatedRequest, @Param('id') id: string) {
    const memberships = await this.prisma.membership.findMany({
      where: { userId: req.user.sub },
      select: { workspaceId: true },
    });
    return this.jobsService.getJob(
      id,
      memberships.map((m) => m.workspaceId),
    );
  }

  @ApiBearerAuth()
  @UseGuards(JwtAuthGuard)
  @Sse('jobs/:id/events')
  streamEvents(@Param('id') id: string): Observable<MessageEvent> {
    return this.jobsService.streamJobEvents(id);
  }

  @UseGuards(InternalSignatureGuard)
  @Post('internal/jobs/:id/done')
  completeJobCallback(@Param('id') id: string, @Body() payload: JobCallbackPayload) {
    return this.jobsService.handleInternalCallback(id, payload);
  }
}
