import { ConflictException, UnauthorizedException } from '@nestjs/common';
import { JwtService } from '@nestjs/jwt';
import { MembershipRole } from '@prisma/client';
import { AuthService } from './auth.service';

describe('AuthService', () => {
  const jwtService = new JwtService({ secret: 'unit-test-jwt-secret' });

  it('registers a new user and creates a default workspace', async () => {
    const mockPrisma = {
      user: {
        findUnique: jest.fn().mockResolvedValue(null),
      },
      $transaction: jest.fn().mockImplementation(async (cb: (tx: unknown) => Promise<unknown>) =>
        cb({
          user: {
            create: jest.fn().mockResolvedValue({
              id: 'u_1',
              email: 'alice@example.com',
              name: 'Alice',
            }),
          },
          workspace: {
            create: jest.fn().mockResolvedValue({
              id: 'ws_1',
              name: "Alice's Workspace",
              slug: 'alice-s-workspace-abc123',
            }),
          },
          membership: {
            create: jest.fn().mockResolvedValue({
              id: 'm_1',
              role: MembershipRole.OWNER,
            }),
          },
        }),
      ),
    };

    const service = new AuthService(mockPrisma as never, jwtService);
    const res = await service.register({
      email: 'Alice@Example.com',
      password: 'Password123!',
      name: 'Alice',
    });

    expect(res.accessToken).toBeTruthy();
    expect(res.user.email).toBe('alice@example.com');
    expect(res.workspaces).toHaveLength(1);
    expect(res.workspaces[0].role).toBe(MembershipRole.OWNER);
  });

  it('throws ConflictException when email already exists', async () => {
    const mockPrisma = {
      user: {
        findUnique: jest.fn().mockResolvedValue({ id: 'u_existing' }),
      },
    };
    const service = new AuthService(mockPrisma as never, jwtService);
    await expect(
      service.register({ email: 'dup@example.com', password: 'Password123!' }),
    ).rejects.toThrow(ConflictException);
  });

  it('throws UnauthorizedException on unknown email during login', async () => {
    const mockPrisma = {
      user: {
        findUnique: jest.fn().mockResolvedValue(null),
      },
    };
    const service = new AuthService(mockPrisma as never, jwtService);
    await expect(
      service.login({ email: 'missing@example.com', password: 'Password123!' }),
    ).rejects.toThrow(UnauthorizedException);
  });
});
