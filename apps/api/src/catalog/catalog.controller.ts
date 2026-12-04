import {
  Body,
  Controller,
  Get,
  Param,
  Post,
  Query,
  Req,
  UseGuards,
} from '@nestjs/common';
import { ApiBearerAuth, ApiTags } from '@nestjs/swagger';
import { IsOptional, IsString, MaxLength } from 'class-validator';
import {
  WorkspaceCallerGuard,
  WorkspaceCallerRequest,
} from '../common/security/workspace-caller.guard';
import { CatalogService } from './catalog.service';

export class ImportCatalogDatasetDto {
  @IsOptional()
  @IsString()
  @MaxLength(120)
  name?: string;
}

@ApiTags('catalog')
@Controller('catalog')
export class CatalogController {
  constructor(private readonly catalogService: CatalogService) {}

  @Get()
  list(
    @Query('q') q?: string,
    @Query('category') category?: string,
    @Query('domain') domain?: string,
    @Query('datasetKind') datasetKind?: string,
  ) {
    return this.catalogService.listCatalog({
      q,
      category,
      domain,
      datasetKind,
    });
  }

  @Get(':slug')
  detail(@Param('slug') slug: string) {
    return this.catalogService.getCatalogItem(slug);
  }

  @ApiBearerAuth()
  @UseGuards(WorkspaceCallerGuard)
  @Post(':slug/import')
  importDataset(
    @Req() req: WorkspaceCallerRequest,
    @Param('slug') slug: string,
    @Body() dto?: ImportCatalogDatasetDto,
  ) {
    return this.catalogService.importToWorkspace(
      req.caller.workspaceId,
      slug,
      dto?.name,
    );
  }
}
