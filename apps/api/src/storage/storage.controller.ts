import {
  BadRequestException,
  Controller,
  ForbiddenException,
  Param,
  Put,
  Req,
} from '@nestjs/common';
import { ApiExcludeController } from '@nestjs/swagger';
import type { Request } from 'express';
import { StorageService } from './storage.service';

const MAX_UPLOAD_BYTES = 50 * 1024 * 1024; // 50 MB

@ApiExcludeController()
@Controller('storage')
export class StorageController {
  constructor(private readonly storageService: StorageService) {}

  @Put('local-upload/:token')
  async handleLocalUpload(
    @Param('token') token: string,
    @Req() req: Request & { rawBody?: Buffer },
  ) {
    if (this.storageService.getDriver() !== 'local') {
      throw new ForbiddenException('Local upload endpoint is disabled when STORAGE_DRIVER=s3');
    }

    const key = this.storageService.verifyLocalUploadToken(token);
    const buffer = await this.readRequestBuffer(req);
    if (buffer.byteLength === 0) {
      throw new BadRequestException('Uploaded file is empty');
    }

    const saved = await this.storageService.writeLocalObject(key, buffer);
    return { ok: true, ...saved };
  }

  private readRequestBuffer(req: Request & { rawBody?: Buffer }): Promise<Buffer> {
    if (req.rawBody && Buffer.isBuffer(req.rawBody) && req.rawBody.byteLength > 0) {
      return Promise.resolve(req.rawBody);
    }
    if (Buffer.isBuffer(req.body) && req.body.byteLength > 0) {
      return Promise.resolve(req.body);
    }
    if (typeof req.body === 'string' && req.body.length > 0) {
      return Promise.resolve(Buffer.from(req.body, 'utf8'));
    }

    return new Promise<Buffer>((resolve, reject) => {
      const chunks: Buffer[] = [];
      let total = 0;
      req.on('data', (chunk: Buffer | string) => {
        const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk, 'utf8');
        total += buf.byteLength;
        if (total > MAX_UPLOAD_BYTES) {
          req.destroy();
          reject(new BadRequestException('File exceeds 50MB limit'));
          return;
        }
        chunks.push(buf);
      });
      req.on('end', () => resolve(Buffer.concat(chunks)));
      req.on('error', (err) => reject(err));
    });
  }
}
