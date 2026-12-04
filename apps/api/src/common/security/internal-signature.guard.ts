import {
  CanActivate,
  ExecutionContext,
  Injectable,
  UnauthorizedException,
} from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { INTERNAL_AUTH_HEADERS } from '@pipeverse/contracts';
import type { Request } from 'express';
import { verifyInternalSignature } from './internal-signature';

type RawBodyRequest = Request & { rawBody?: Buffer };

@Injectable()
export class InternalSignatureGuard implements CanActivate {
  constructor(private readonly config: ConfigService) {}

  canActivate(context: ExecutionContext): boolean {
    const req = context.switchToHttp().getRequest<RawBodyRequest>();
    const secret = this.config.get<string>('INTERNAL_SERVICE_SECRET') ?? '';
    const timestamp = req.header(INTERNAL_AUTH_HEADERS.TIMESTAMP);
    const signature = req.header(INTERNAL_AUTH_HEADERS.SIGNATURE);

    const rawBody =
      req.rawBody !== undefined
        ? req.rawBody
        : req.body && Object.keys(req.body as Record<string, unknown>).length > 0
          ? JSON.stringify(req.body)
          : '';

    const valid = verifyInternalSignature({
      secret,
      timestamp,
      signature,
      method: req.method,
      path: req.originalUrl || req.url,
      rawBody,
    });

    if (!valid) {
      throw new UnauthorizedException('Invalid or expired internal service signature');
    }

    return true;
  }
}
