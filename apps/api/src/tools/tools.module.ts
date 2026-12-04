import { Module } from '@nestjs/common';
import { ApiKeysModule } from '../api-keys/api-keys.module';
import { AuthModule } from '../auth/auth.module';
import { CatalogModule } from '../catalog/catalog.module';
import { WorkspaceCallerGuard } from '../common/security/workspace-caller.guard';
import { McpController } from './mcp.controller';
import { ToolRegistryService } from './tool-registry.service';
import { ToolsController } from './tools.controller';
import { ToolsService } from './tools.service';

@Module({
  imports: [AuthModule, ApiKeysModule, CatalogModule],
  controllers: [ToolsController, McpController],
  providers: [ToolRegistryService, ToolsService, WorkspaceCallerGuard],
  exports: [ToolRegistryService, ToolsService],
})
export class ToolsModule {}
