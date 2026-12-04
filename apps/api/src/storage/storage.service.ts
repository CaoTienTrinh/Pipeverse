import {
  GetObjectCommand,
  HeadBucketCommand,
  PutObjectCommand,
  S3Client,
} from '@aws-sdk/client-s3';
import { getSignedUrl } from '@aws-sdk/s3-request-presigner';
import {
  BadRequestException,
  Injectable,
  UnauthorizedException,
} from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import type { ComponentCheck } from '@pipeverse/contracts';
import { createHmac, timingSafeEqual } from 'crypto';
import * as fsSync from 'fs';
import * as fs from 'fs/promises';
import * as path from 'path';

const SAFE_SEGMENT = /^[a-zA-Z0-9._-]+$/;

function resolveRepoRoot(): string {
  let current = __dirname;
  for (let i = 0; i < 8; i++) {
    const pkgPath = path.join(current, 'package.json');
    if (fsSync.existsSync(pkgPath)) {
      try {
        const pkg = JSON.parse(fsSync.readFileSync(pkgPath, 'utf8')) as {
          workspaces?: unknown;
        };
        if (pkg.workspaces) {
          return current;
        }
      } catch {
        // continue searching
      }
    }
    const parent = path.dirname(current);
    if (parent === current) break;
    current = parent;
  }
  return process.cwd();
}

interface LocalUploadTokenPayload {
  key: string;
  exp: number;
}

@Injectable()
export class StorageService {
  private readonly driver: 'local' | 's3';
  private readonly localRootDir: string;
  private readonly client: S3Client;
  private readonly bucket: string;
  private readonly signingSecret: string;
  private readonly publicApiBaseUrl: string;

  constructor(private readonly config: ConfigService) {
    const rawDriver = this.config.get<string>('STORAGE_DRIVER', 'local').toLowerCase();
    this.driver = rawDriver === 's3' ? 's3' : 'local';

    const localDir = this.config.get<string>('LOCAL_STORAGE_DIR', '.local-storage');
    this.localRootDir = path.isAbsolute(localDir)
      ? localDir
      : path.resolve(resolveRepoRoot(), localDir);

    const endpoint = this.config.get<string>('S3_ENDPOINT', 'http://127.0.0.1:9000');
    const region = this.config.get<string>('S3_REGION', 'us-east-1');
    const accessKeyId = this.config.get<string>('S3_ACCESS_KEY', 'minioadmin');
    const secretAccessKey = this.config.get<string>('S3_SECRET_KEY', 'minioadmin_dev_secret');
    const forcePathStyle =
      this.config.get<string>('S3_FORCE_PATH_STYLE', 'true').toLowerCase() !== 'false';

    this.bucket = this.config.get<string>('S3_BUCKET', 'pipeverse-data');
    this.signingSecret = this.config.get<string>(
      'INTERNAL_SERVICE_SECRET',
      'dev-local-upload-secret',
    );
    const port = this.config.get<string>('API_PORT', '4000');
    this.publicApiBaseUrl = this.config
      .get<string>('NEXT_PUBLIC_API_URL', `http://localhost:${port}`)
      .replace(/\/+$/, '');

    this.client = new S3Client({
      endpoint,
      region,
      forcePathStyle,
      credentials: { accessKeyId, secretAccessKey },
    });
  }

  getDriver(): 'local' | 's3' {
    return this.driver;
  }

  buildWorkspaceKey(
    workspaceId: string,
    folder: 'raw' | 'parquet' | 'profiles' | 'results',
    ...segments: string[]
  ): string {
    if (
      !workspaceId ||
      !SAFE_SEGMENT.test(workspaceId) ||
      workspaceId === '.' ||
      workspaceId === '..'
    ) {
      throw new BadRequestException('Invalid workspace identifier');
    }
    const cleanSegments = segments.map((segment) => {
      const trimmed = segment.trim();
      if (
        !trimmed ||
        trimmed === '.' ||
        trimmed === '..' ||
        trimmed.includes('/') ||
        trimmed.includes('\\')
      ) {
        throw new BadRequestException(`Unsafe storage path segment: ${segment}`);
      }
      return trimmed;
    });
    return `workspaces/${workspaceId}/${folder}/${cleanSegments.join('/')}`;
  }

  private resolveSafeLocalPath(key: string): string {
    if (!key || key.startsWith('/') || key.includes('\\')) {
      throw new BadRequestException('Invalid storage key');
    }
    const normalized = path.posix.normalize(key);
    if (!normalized.startsWith('workspaces/')) {
      throw new BadRequestException('Storage key must be workspace-scoped');
    }
    const fullPath = path.resolve(this.localRootDir, normalized);
    if (!fullPath.startsWith(this.localRootDir + path.sep)) {
      throw new BadRequestException('Storage path escapes local root');
    }
    return fullPath;
  }

  createLocalUploadToken(key: string, expiresInSeconds = 900): string {
    const payload: LocalUploadTokenPayload = {
      key,
      exp: Math.floor(Date.now() / 1000) + expiresInSeconds,
    };
    const encoded = Buffer.from(JSON.stringify(payload), 'utf8').toString('base64url');
    const sig = createHmac('sha256', this.signingSecret)
      .update(encoded)
      .digest('base64url');
    return `${encoded}.${sig}`;
  }

  verifyLocalUploadToken(token: string): string {
    const parts = token.split('.');
    if (parts.length !== 2) {
      throw new UnauthorizedException('Malformed upload token');
    }
    const [encoded, sig] = parts;
    const expected = createHmac('sha256', this.signingSecret)
      .update(encoded)
      .digest('base64url');
    const sigBuf = Buffer.from(sig, 'utf8');
    const expBuf = Buffer.from(expected, 'utf8');
    if (sigBuf.length !== expBuf.length || !timingSafeEqual(sigBuf, expBuf)) {
      throw new UnauthorizedException('Invalid upload token signature');
    }

    let payload: LocalUploadTokenPayload;
    try {
      payload = JSON.parse(
        Buffer.from(encoded, 'base64url').toString('utf8'),
      ) as LocalUploadTokenPayload;
    } catch {
      throw new UnauthorizedException('Invalid upload token payload');
    }

    if (!payload.key || typeof payload.exp !== 'number' || payload.exp < Math.floor(Date.now() / 1000)) {
      throw new UnauthorizedException('Upload token expired');
    }
    return payload.key;
  }

  async createPresignedUploadUrl(
    key: string,
    contentType = 'text/csv',
    expiresInSeconds = 900,
  ): Promise<string> {
    if (this.driver === 'local') {
      const token = this.createLocalUploadToken(key, expiresInSeconds);
      return `${this.publicApiBaseUrl}/storage/local-upload/${token}`;
    }

    const command = new PutObjectCommand({
      Bucket: this.bucket,
      Key: key,
      ContentType: contentType,
    });
    return getSignedUrl(this.client, command, { expiresIn: expiresInSeconds });
  }

  async writeLocalObject(key: string, data: Buffer): Promise<{ key: string; sizeBytes: number }> {
    const fullPath = this.resolveSafeLocalPath(key);
    await fs.mkdir(path.dirname(fullPath), { recursive: true });
    await fs.writeFile(fullPath, data);
    return { key, sizeBytes: data.byteLength };
  }

  async readJson<T>(key: string): Promise<T | null> {
    if (this.driver === 'local') {
      try {
        const fullPath = this.resolveSafeLocalPath(key);
        const content = await fs.readFile(fullPath, 'utf8');
        return JSON.parse(content) as T;
      } catch {
        return null;
      }
    }

    try {
      const resp = await this.client.send(
        new GetObjectCommand({ Bucket: this.bucket, Key: key }),
      );
      const bodyStr = await resp.Body?.transformToString('utf-8');
      if (!bodyStr) return null;
      return JSON.parse(bodyStr) as T;
    } catch {
      return null;
    }
  }

  async checkHealth(): Promise<ComponentCheck> {
    const start = Date.now();
    if (this.driver === 'local') {
      try {
        await fs.mkdir(this.localRootDir, { recursive: true });
        return {
          status: 'ok',
          latency_ms: Date.now() - start,
          detail: 'driver=local',
        };
      } catch (err) {
        return {
          status: 'error',
          latency_ms: Date.now() - start,
          detail: err instanceof Error ? err.message : 'Local storage not writable',
        };
      }
    }

    try {
      await this.client.send(new HeadBucketCommand({ Bucket: this.bucket }));
      return {
        status: 'ok',
        latency_ms: Date.now() - start,
        detail: 'driver=s3',
      };
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Object storage unreachable';
      return {
        status: 'degraded',
        latency_ms: Date.now() - start,
        detail: message,
      };
    }
  }
}
