import { Global, Module } from '@nestjs/common';
import { PythonClientService } from './python-client.service';

@Global()
@Module({
  providers: [PythonClientService],
  exports: [PythonClientService],
})
export class PythonClientModule {}
