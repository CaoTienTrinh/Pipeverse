import { Module } from '@nestjs/common';
import { ApiKeysModule } from '../api-keys/api-keys.module';
import { AuthModule } from '../auth/auth.module';
import { WorkspaceCallerGuard } from '../common/security/workspace-caller.guard';
import { CatalogController } from './catalog.controller';
import { CatalogService } from './catalog.service';

@Module({
  imports: [AuthModule, ApiKeysModule],
  controllers: [CatalogController],
  providers: [CatalogService, WorkspaceCallerGuard],
  exports: [CatalogService],
})
export class CatalogModule {}
