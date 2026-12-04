import { Module } from '@nestjs/common';
import { ConfigModule } from '@nestjs/config';
import * as path from 'path';
import { ApiKeysModule } from './api-keys/api-keys.module';
import { AuthModule } from './auth/auth.module';
import { CatalogModule } from './catalog/catalog.module';
import { DatasetsModule } from './datasets/datasets.module';
import { HealthModule } from './health/health.module';
import { JobsModule } from './jobs/jobs.module';
import {
  AiModule,
  AnalysesModule,
  DashboardsModule,
  PacksModule,
} from './modules/feature-scaffolds.module';
import { PrismaModule } from './prisma/prisma.module';
import { PythonClientModule } from './python-client/python-client.module';
import { StorageModule } from './storage/storage.module';
import { ToolsModule } from './tools/tools.module';

@Module({
  imports: [
    ConfigModule.forRoot({
      isGlobal: true,
      envFilePath: [
        path.resolve(process.cwd(), '.env'),
        path.resolve(process.cwd(), '../../.env'),
      ],
    }),
    PrismaModule,
    StorageModule,
    PythonClientModule,
    AuthModule,
    ApiKeysModule,
    HealthModule,
    JobsModule,
    DatasetsModule,
    CatalogModule,
    ToolsModule,
    AnalysesModule,
    DashboardsModule,
    PacksModule,
    AiModule,
  ],
})
export class AppModule {}
