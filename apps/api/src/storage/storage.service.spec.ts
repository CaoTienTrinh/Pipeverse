import { BadRequestException } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { StorageService } from './storage.service';

describe('StorageService', () => {
  const config = new ConfigService({
    S3_ENDPOINT: 'http://127.0.0.1:9000',
    S3_BUCKET: 'pipeverse-data',
  });
  const service = new StorageService(config);

  it('builds workspace-scoped storage keys', () => {
    const key = service.buildWorkspaceKey('ws_123', 'raw', 'ds_1', 'sales.csv');
    expect(key).toBe('workspaces/ws_123/raw/ds_1/sales.csv');
  });

  it('rejects path traversal segments', () => {
    expect(() =>
      service.buildWorkspaceKey('ws_123', 'raw', '..', 'secret.csv'),
    ).toThrow(BadRequestException);

    expect(() =>
      service.buildWorkspaceKey('../other', 'raw', 'file.csv'),
    ).toThrow(BadRequestException);
  });

  it('signs and verifies local upload tokens', () => {
    const token = service.createLocalUploadToken('workspaces/ws_123/raw/ds_1/test.csv', 120);
    expect(service.verifyLocalUploadToken(token)).toBe('workspaces/ws_123/raw/ds_1/test.csv');
    expect(() => service.verifyLocalUploadToken(`${token}tampered`)).toThrow();
  });
});
