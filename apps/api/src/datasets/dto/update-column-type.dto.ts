import { ApiProperty } from '@nestjs/swagger';
import type { ColumnSemanticType, ColumnSubType } from '@pipeverse/contracts';
import { IsIn, IsOptional } from 'class-validator';

export const ALLOWED_COLUMN_TYPES: ColumnSemanticType[] = [
  'numeric',
  'categorical',
  'ordinal',
  'datetime',
  'text',
  'geo',
  'id',
  'boolean',
];

export const ALLOWED_COLUMN_SUB_TYPES: ColumnSubType[] = [
  'integer',
  'float',
  'currency',
  'percentage',
  'duration',
  'nominal',
  'likert',
  'level',
  'binary',
  'date',
  'time',
  'datetime',
  'free_text',
  'coordinate',
  'admin_area',
  'identifier',
];

export class UpdateColumnTypeDto {
  @ApiProperty({ required: false, enum: ALLOWED_COLUMN_TYPES, example: 'numeric' })
  @IsOptional()
  @IsIn(ALLOWED_COLUMN_TYPES)
  userType?: ColumnSemanticType;

  @ApiProperty({ required: false, enum: ALLOWED_COLUMN_SUB_TYPES, example: 'currency' })
  @IsOptional()
  @IsIn(ALLOWED_COLUMN_SUB_TYPES)
  userSubType?: ColumnSubType;
}
