import { ApiProperty } from '@nestjs/swagger';
import { IsOptional, IsString, Matches, MaxLength, MinLength } from 'class-validator';

export class CreateDatasetDto {
  @ApiProperty({ example: 'Đơn hàng quán cà phê 6 tháng' })
  @IsString()
  @MinLength(1)
  @MaxLength(120)
  name!: string;

  @ApiProperty({ example: 'sales_orders.xlsx' })
  @IsString()
  @Matches(/^[a-zA-Z0-9._ -]+\.(csv|tsv|xlsx|json|jsonl|ndjson|parquet)$/i, {
    message:
      'Supported file extensions: .csv, .tsv, .xlsx, .json, .jsonl, .ndjson, .parquet',
  })
  filename!: string;

  @ApiProperty({ required: false, example: 'text/csv' })
  @IsOptional()
  @IsString()
  contentType?: string;

  @ApiProperty({ required: false, example: 'Sheet1' })
  @IsOptional()
  @IsString()
  @MaxLength(100)
  sheetName?: string;

  @ApiProperty({ required: false, example: 'data.orders' })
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
