import { ApiProperty } from '@nestjs/swagger';
import type { BusinessColumnMapping } from '@pipeverse/contracts';
import { IsObject, IsOptional } from 'class-validator';

export class RunBusinessAnalysisDto {
  @ApiProperty({ required: false })
  @IsOptional()
  @IsObject()
  mapping?: BusinessColumnMapping;
}
