import { Module } from '@nestjs/common';
import { AuthModule } from '../auth/auth.module';
import { InternalSignatureGuard } from '../common/security/internal-signature.guard';
import { JobsController } from './jobs.controller';
import { JobsService } from './jobs.service';

@Module({
  imports: [AuthModule],
  controllers: [JobsController],
  providers: [JobsService, InternalSignatureGuard],
  exports: [JobsService],
})
export class JobsModule {}
