import {
  ArrayNotEmpty,
  IsArray,
  IsIn,
  IsInt,
  IsOptional,
  IsString,
  Max,
  MaxLength,
  Min,
  MinLength,
} from 'class-validator';
import type { ApiKeyScope } from '@pipeverse/contracts';

export class CreateApiKeyDto {
  @IsString()
  @MinLength(2)
  @MaxLength(80)
  name!: string;

  @IsOptional()
  @IsString()
  workspaceId?: string;

  @IsOptional()
  @IsArray()
  @ArrayNotEmpty()
  @IsIn(['tools:read', 'tools:write'], { each: true })
  scopes?: ApiKeyScope[];

  @IsOptional()
  @IsInt()
  @Min(5)
  @Max(1200)
  rateLimitPerMin?: number;

  @IsOptional()
  @IsInt()
  @Min(1)
  @Max(365)
  expiresInDays?: number;
}
