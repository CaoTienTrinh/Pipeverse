import { ApiProperty } from '@nestjs/swagger';
import {
  IsIn,
  IsObject,
  IsOptional,
  IsString,
  IsUrl,
  MaxLength,
  MinLength,
} from 'class-validator';

export class ImportApiDatasetDto {
  @ApiProperty({ example: 'Đơn hàng từ REST API POS' })
  @IsString()
  @MinLength(1)
  @MaxLength(120)
  name!: string;

  @ApiProperty({ example: 'https://dummyjson.com/products' })
  @IsUrl({ protocols: ['http', 'https'], require_protocol: true })
  url!: string;

  @ApiProperty({ required: false, enum: ['GET', 'POST'], default: 'GET' })
  @IsOptional()
  @IsIn(['GET', 'POST'])
  method?: 'GET' | 'POST';

  @ApiProperty({ required: false, description: 'Optional Bearer token (never persisted in DB)' })
  @IsOptional()
  @IsString()
  @MaxLength(2048)
  bearerToken?: string;

  @ApiProperty({ required: false, description: 'Optional custom request headers (never persisted in DB)' })
  @IsOptional()
  @IsObject()
  headers?: Record<string, string>;

  @ApiProperty({ required: false, example: 'products' })
  @IsOptional()
  @IsString()
  @MaxLength(120)
  recordsPath?: string;

  @ApiProperty({ required: false })
  @IsOptional()
  @IsString()
  @MaxLength(500)
  description?: string;

  @ApiProperty({ required: false })
  @IsOptional()
  @IsString()
  workspaceId?: string;
}
