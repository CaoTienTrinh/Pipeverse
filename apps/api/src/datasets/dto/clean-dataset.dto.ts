import { ApiProperty } from '@nestjs/swagger';
import type {
  CleaningActionType,
  CleaningStrategy,
} from '@pipeverse/contracts';
import { Type } from 'class-transformer';
import {
  ArrayMaxSize,
  ArrayMinSize,
  IsArray,
  IsIn,
  IsOptional,
  IsString,
  MaxLength,
  ValidateNested,
} from 'class-validator';

export const ALLOWED_CLEANING_ACTIONS: CleaningActionType[] = [
  'drop_duplicates',
  'fill_missing',
  'handle_outliers',
  'normalize_column',
  'drop_columns',
];

export const ALLOWED_CLEANING_STRATEGIES: CleaningStrategy[] = [
  'mean',
  'median',
  'mode',
  'forward_fill',
  'constant',
  'drop_rows',
  'clip_iqr',
  'remove_iqr',
  'trim',
  'lowercase',
  'uppercase',
  'cast_numeric',
  'cast_datetime',
];

export class CleaningStepDto {
  @ApiProperty({ enum: ALLOWED_CLEANING_ACTIONS })
  @IsIn(ALLOWED_CLEANING_ACTIONS)
  action!: CleaningActionType;

  @ApiProperty({ required: false })
  @IsOptional()
  @IsString()
  column?: string;

  @ApiProperty({ required: false, type: [String] })
  @IsOptional()
  @IsArray()
  @IsString({ each: true })
  columns?: string[];

  @ApiProperty({ required: false, enum: ALLOWED_CLEANING_STRATEGIES })
  @IsOptional()
  @IsIn(ALLOWED_CLEANING_STRATEGIES)
  strategy?: CleaningStrategy;

  @ApiProperty({ required: false })
  @IsOptional()
  constantValue?: string | number | boolean;
}

export class CleanDatasetDto {
  @ApiProperty({ type: [CleaningStepDto] })
  @IsArray()
  @ArrayMinSize(1)
  @ArrayMaxSize(10)
  @ValidateNested({ each: true })
  @Type(() => CleaningStepDto)
  steps!: CleaningStepDto[];

  @ApiProperty({ required: false })
  @IsOptional()
  @IsString()
  @MaxLength(200)
  note?: string;
}
