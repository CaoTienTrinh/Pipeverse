import {
  Body,
  Controller,
  Get,
  HttpCode,
  Param,
  Post,
  Query,
  Req,
  UseGuards,
} from '@nestjs/common';
import { ApiBearerAuth, ApiTags } from '@nestjs/swagger';
import type { ToolExportFormat, ToolResponseMode } from '@pipeverse/contracts';
import {
  WorkspaceCallerGuard,
  WorkspaceCallerRequest,
} from '../common/security/workspace-caller.guard';
import { ToolRegistryService } from './tool-registry.service';
import { ToolsService } from './tools.service';

@ApiTags('tools')
@Controller('v1/tools')
export class ToolsController {
  constructor(
    private readonly registry: ToolRegistryService,
    private readonly toolsService: ToolsService,
  ) {}

  @Get()
  listTools(@Query('format') format?: string) {
    const safeFormat: ToolExportFormat =
      format === 'openai' || format === 'mcp' ? format : 'raw';
    return this.registry.exportTools(safeFormat);
  }

  @ApiBearerAuth()
  @UseGuards(WorkspaceCallerGuard)
  @Get('audit-logs')
  listAuditLogs(
    @Req() req: WorkspaceCallerRequest,
    @Query('limit') limit?: string,
  ) {
    return this.toolsService.listAuditLogs(
      req.caller.workspaceId,
      limit ? Number(limit) : 30,
    );
  }

  @ApiBearerAuth()
  @UseGuards(WorkspaceCallerGuard)
  @Post(':toolName/invoke')
  @HttpCode(200)
  invokeTool(
    @Req() req: WorkspaceCallerRequest,
    @Param('toolName') toolName: string,
    @Query('mode') modeQuery?: string,
    @Body() body?: Record<string, unknown>,
  ) {
    const bodyInput =
      body &&
      typeof body === 'object' &&
      body.input &&
      typeof body.input === 'object' &&
      !Array.isArray(body.input)
        ? (body.input as Record<string, unknown>)
        : (body ?? {});

    const requestedMode =
      modeQuery === 'compact' || body?.responseMode === 'compact'
        ? ('compact' as ToolResponseMode)
        : ('full' as ToolResponseMode);

    return this.toolsService.invoke(
      req.caller,
      decodeURIComponent(toolName),
      bodyInput,
      { responseMode: requestedMode },
    );
  }
}
