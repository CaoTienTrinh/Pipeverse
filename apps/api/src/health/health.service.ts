import { Injectable, OnModuleDestroy } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import type {
  ComponentCheck,
  ComponentHealthStatus,
  HealthCheckResponse,
} from '@pipeverse/contracts';
import Redis from 'ioredis';
import { PrismaService } from '../prisma/prisma.service';
import { PythonClientService } from '../python-client/python-client.service';
import { StorageService } from '../storage/storage.service';

@Injectable()
export class HealthService implements OnModuleDestroy {
  private readonly redis: Redis;

  constructor(
    private readonly config: ConfigService,
    private readonly prisma: PrismaService,
    private readonly storage: StorageService,
    private readonly pythonClient: PythonClientService,
  ) {
    const redisUrl = this.config.get<string>('REDIS_URL', 'redis://127.0.0.1:6379/0');
    this.redis = new Redis(redisUrl, {
      lazyConnect: true,
      maxRetriesPerRequest: 1,
      connectTimeout: 2000,
    });
    this.redis.on('error', () => {
      // Errors are surfaced cleanly through checkRedis()
    });
  }

  async onModuleDestroy(): Promise<void> {
    try {
      await this.redis.quit();
    } catch {
      this.redis.disconnect();
    }
  }

  getLiveness(): HealthCheckResponse {
    return {
      status: 'ok',
      service: 'pipeverse-api',
      version: '0.1.0',
      timestamp: new Date().toISOString(),
      checks: {
        api: { status: 'ok', latency_ms: 0 },
      },
    };
  }

  private async checkPostgres(): Promise<ComponentCheck> {
    const start = Date.now();
    try {
      await this.prisma.$queryRaw`SELECT 1`;
      return { status: 'ok', latency_ms: Date.now() - start };
    } catch (err) {
      return {
        status: 'error',
        latency_ms: Date.now() - start,
        detail: err instanceof Error ? err.message : 'PostgreSQL unreachable',
      };
    }
  }

  private async checkRedis(): Promise<ComponentCheck> {
    const start = Date.now();
    try {
      if (this.redis.status === 'wait') {
        await this.redis.connect();
      }
      const pong = await this.redis.ping();
      return {
        status: pong === 'PONG' ? 'ok' : 'degraded',
        latency_ms: Date.now() - start,
      };
    } catch (err) {
      return {
        status: 'error',
        latency_ms: Date.now() - start,
        detail: err instanceof Error ? err.message : 'Redis unreachable',
      };
    }
  }

  private async checkPython(): Promise<ComponentCheck> {
    const start = Date.now();
    try {
      const pyHealth = await this.pythonClient.getHealth();
      return {
        status: pyHealth.status,
        latency_ms: Date.now() - start,
        detail: `service=${pyHealth.service}`,
      };
    } catch (err) {
      return {
        status: 'error',
        latency_ms: Date.now() - start,
        detail: err instanceof Error ? err.message : 'Python analytics service unreachable',
      };
    }
  }

  async getReadiness(): Promise<HealthCheckResponse> {
    const [postgres, redis, storage, python] = await Promise.all([
      this.checkPostgres(),
      this.checkRedis(),
      this.storage.checkHealth(),
      this.checkPython(),
    ]);

    const checks: Record<string, ComponentCheck> = {
      postgres,
      redis,
      storage,
      python_analytics: python,
    };

    const statuses = Object.values(checks).map((c) => c.status);
    let overall: ComponentHealthStatus = 'ok';
    if (statuses.includes('error')) {
      overall = 'error';
    } else if (statuses.includes('degraded')) {
      overall = 'degraded';
    }

    return {
      status: overall,
      service: 'pipeverse-api',
      version: '0.1.0',
      timestamp: new Date().toISOString(),
      checks,
    };
  }
}
