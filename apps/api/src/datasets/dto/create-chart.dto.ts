import { ApiProperty } from '@nestjs/swagger';
import type { ChartKindRequest, ChartOptions } from '@pipeverse/contracts';
import {
  ArrayMaxSize,
  ArrayMinSize,
  IsArray,
  IsIn,
  IsObject,
  IsOptional,
  IsString,
} from 'class-validator';

export const ALLOWED_CHART_KINDS: ChartKindRequest[] = [
  'auto',
  'histogram',
  'boxplot',
  'bar',
  'timeseries',
  'scatter',
  'heatmap',
  'treemap',
  'donut',
  'likert',
  'qqplot',
  'missing_matrix',
];

export class CreateChartDto {
  @ApiProperty({ enum: ALLOWED_CHART_KINDS, default: 'auto' })
  @IsOptional()
  @IsIn(ALLOWED_CHART_KINDS)
  kind?: ChartKindRequest;

  @ApiProperty({ example: ['amount'] })
  @IsArray()
  @ArrayMinSize(0)
  @ArrayMaxSize(12)
  @IsString({ each: true })
  columns!: string[];

  @ApiProperty({ required: false, default: [] })
  @IsOptional()
  @IsArray()
  filters?: Array<Record<string, unknown>>;

  @ApiProperty({ required: false })
  @IsOptional()
  @IsObject()
  options?: ChartOptions;
}
