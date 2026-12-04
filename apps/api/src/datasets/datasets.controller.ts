import {
  Body,
  Controller,
  Get,
  Param,
  Patch,
  Post,
  Query,
  Req,
  UseGuards,
} from '@nestjs/common';
import { ApiBearerAuth, ApiTags } from '@nestjs/swagger';
import { AuthenticatedRequest, JwtAuthGuard } from '../auth/jwt-auth.guard';
import { DatasetsService } from './datasets.service';
import { RunBusinessAnalysisDto } from './dto/business-analysis.dto';
import { CleanDatasetDto } from './dto/clean-dataset.dto';
import { CreateChartDto } from './dto/create-chart.dto';
import { CreateDatasetDto } from './dto/create-dataset.dto';
import { ImportApiDatasetDto } from './dto/import-api-dataset.dto';
import { UpdateColumnTypeDto } from './dto/update-column-type.dto';

@ApiTags('datasets')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard)
@Controller('datasets')
export class DatasetsController {
  constructor(private readonly datasetsService: DatasetsService) {}

  @Get()
  list(
    @Req() req: AuthenticatedRequest,
    @Query('workspaceId') workspaceId?: string,
  ) {
    return this.datasetsService.listDatasets(req.user.sub, workspaceId);
  }

  @Post()
  create(@Req() req: AuthenticatedRequest, @Body() dto: CreateDatasetDto) {
    return this.datasetsService.createDataset(req.user.sub, dto);
  }

  @Post('import-api')
  importFromApi(
    @Req() req: AuthenticatedRequest,
    @Body() dto: ImportApiDatasetDto,
  ) {
    return this.datasetsService.importApiDataset(req.user.sub, dto);
  }

  @Post(':id/complete')
  complete(@Req() req: AuthenticatedRequest, @Param('id') id: string) {
    return this.datasetsService.completeUpload(req.user.sub, id);
  }

  @Get(':id/overview')
  overview(@Req() req: AuthenticatedRequest, @Param('id') id: string) {
    return this.datasetsService.getOverview(req.user.sub, id);
  }

  @Patch(':id/columns/:col')
  updateColumn(
    @Req() req: AuthenticatedRequest,
    @Param('id') id: string,
    @Param('col') col: string,
    @Body() dto: UpdateColumnTypeDto,
  ) {
    return this.datasetsService.updateColumnType(
      req.user.sub,
      id,
      decodeURIComponent(col),
      dto,
    );
  }

  @Get(':id/preview')
  preview(
    @Req() req: AuthenticatedRequest,
    @Param('id') id: string,
    @Query('page') page?: string,
    @Query('limit') limit?: string,
  ) {
    return this.datasetsService.getPreview(
      req.user.sub,
      id,
      page ? Number(page) : 1,
      limit ? Number(limit) : 20,
    );
  }

  @Post(':id/charts')
  createChart(
    @Req() req: AuthenticatedRequest,
    @Param('id') id: string,
    @Body() dto: CreateChartDto,
  ) {
    return this.datasetsService.buildChart(req.user.sub, id, dto);
  }

  @Post(':id/visual-board')
  getVisualBoard(@Req() req: AuthenticatedRequest, @Param('id') id: string) {
    return this.datasetsService.getVisualBoard(req.user.sub, id);
  }

  @Post(':id/business-analysis')
  runBusinessAnalysis(
    @Req() req: AuthenticatedRequest,
    @Param('id') id: string,
    @Body() dto: RunBusinessAnalysisDto,
  ) {
    return this.datasetsService.runBusinessAnalysis(req.user.sub, id, dto);
  }

  @Post(':id/clean')
  cleanDataset(
    @Req() req: AuthenticatedRequest,
    @Param('id') id: string,
    @Body() dto: CleanDatasetDto,
  ) {
    return this.datasetsService.cleanDataset(req.user.sub, id, dto);
  }

  @Get(':id/versions')
  listVersions(@Req() req: AuthenticatedRequest, @Param('id') id: string) {
    return this.datasetsService.listVersions(req.user.sub, id);
  }

  @Post(':id/versions/:versionId/activate')
  activateVersion(
    @Req() req: AuthenticatedRequest,
    @Param('id') id: string,
    @Param('versionId') versionId: string,
  ) {
    return this.datasetsService.activateVersion(req.user.sub, id, versionId);
  }
}
