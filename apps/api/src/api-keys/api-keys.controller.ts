import {
  Body,
  Controller,
  Delete,
  Get,
  Param,
  Post,
  Query,
  Req,
  UseGuards,
} from '@nestjs/common';
import { ApiBearerAuth, ApiTags } from '@nestjs/swagger';
import { AuthenticatedRequest, JwtAuthGuard } from '../auth/jwt-auth.guard';
import { ApiKeysService } from './api-keys.service';
import { CreateApiKeyDto } from './dto/create-api-key.dto';

@ApiTags('api-keys')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard)
@Controller('api-keys')
export class ApiKeysController {
  constructor(private readonly apiKeysService: ApiKeysService) {}

  @Get()
  list(
    @Req() req: AuthenticatedRequest,
    @Query('workspaceId') workspaceId?: string,
  ) {
    return this.apiKeysService.listKeys(req.user.sub, workspaceId);
  }

  @Post()
  create(@Req() req: AuthenticatedRequest, @Body() dto: CreateApiKeyDto) {
    return this.apiKeysService.createKey(req.user.sub, dto);
  }

  @Delete(':id')
  revoke(@Req() req: AuthenticatedRequest, @Param('id') id: string) {
    return this.apiKeysService.revokeKey(req.user.sub, id);
  }
}
