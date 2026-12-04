import {
  Body,
  Controller,
  HttpCode,
  Post,
  Req,
  Res,
  UseGuards,
} from '@nestjs/common';
import { ApiBearerAuth, ApiTags } from '@nestjs/swagger';
import type { Response } from 'express';
import {
  WorkspaceCallerGuard,
  WorkspaceCallerRequest,
} from '../common/security/workspace-caller.guard';
import { ToolRegistryService } from './tool-registry.service';
import { ToolsService } from './tools.service';

interface JsonRpcRequest {
  jsonrpc?: string;
  id?: string | number | null;
  method?: string;
  params?: Record<string, unknown>;
}

@ApiTags('mcp')
@ApiBearerAuth()
@UseGuards(WorkspaceCallerGuard)
@Controller('v1/mcp')
export class McpController {
  constructor(
    private readonly registry: ToolRegistryService,
    private readonly toolsService: ToolsService,
  ) {}

  @Post()
  @HttpCode(200)
  async handleRpc(
    @Req() req: WorkspaceCallerRequest,
    @Body() rpc: JsonRpcRequest,
    @Res({ passthrough: true }) res: Response,
  ) {
    const id = rpc?.id ?? null;
    const method = rpc?.method ?? '';

    if (method === 'notifications/initialized') {
      res.status(202);
      return;
    }

    if (method === 'initialize') {
      return {
        jsonrpc: '2.0',
        id,
        result: {
          protocolVersion: '2025-03-26',
          capabilities: {
            tools: { listChanged: false },
          },
          serverInfo: {
            name: 'pipeverse-b2b-analytics-mcp',
            version: '1.0.0',
          },
        },
      };
    }

    if (method === 'ping') {
      return {
        jsonrpc: '2.0',
        id,
        result: {},
      };
    }

    if (method === 'tools/list') {
      const exported = this.registry.exportTools('mcp') as {
        tools: unknown[];
      };
      return {
        jsonrpc: '2.0',
        id,
        result: {
          tools: exported.tools,
        },
      };
    }

    if (method === 'tools/call') {
      const toolName =
        typeof rpc.params?.name === 'string' ? rpc.params.name : '';
      const args =
        rpc.params?.arguments && typeof rpc.params.arguments === 'object'
          ? (rpc.params.arguments as Record<string, unknown>)
          : {};

      if (!toolName) {
        return {
          jsonrpc: '2.0',
          id,
          error: {
            code: -32602,
            message: 'Invalid params: missing tool name',
          },
        };
      }

      try {
        const invoked = await this.toolsService.invoke(
          req.caller,
          toolName,
          args,
          { responseMode: 'compact' },
        );
        return {
          jsonrpc: '2.0',
          id,
          result: {
            content: [
              {
                type: 'text',
                text: JSON.stringify(invoked, null, 2),
              },
            ],
            structuredContent: invoked,
            isError: false,
          },
        };
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Tool execution failed';
        return {
          jsonrpc: '2.0',
          id,
          result: {
            content: [
              {
                type: 'text',
                text: `Error invoking '${toolName}': ${msg}`,
              },
            ],
            isError: true,
          },
        };
      }
    }

    return {
      jsonrpc: '2.0',
      id,
      error: {
        code: -32601,
        message: `Method not found: ${method}`,
      },
    };
  }
}
