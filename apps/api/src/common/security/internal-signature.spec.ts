import {
  signInternalRequest,
  verifyInternalSignature,
} from './internal-signature';

describe('internal-signature', () => {
  const secret = 'test-internal-hmac-secret-32-bytes';

  it('verifies a freshly signed request', () => {
    const body = JSON.stringify({ job_id: 'j1', status: 'completed' });
    const now = 1700000000;
    const { timestamp, signature } = signInternalRequest(
      secret,
      'POST',
      '/internal/jobs/j1/done',
      body,
      String(now),
    );

    expect(
      verifyInternalSignature({
        secret,
        timestamp,
        signature,
        method: 'POST',
        path: '/internal/jobs/j1/done',
        rawBody: body,
        nowSeconds: now + 5,
      }),
    ).toBe(true);
  });

  it('rejects expired timestamps beyond replay window', () => {
    const now = 1700000000;
    const { timestamp, signature } = signInternalRequest(
      secret,
      'GET',
      '/internal/health',
      '',
      String(now - 120),
    );

    expect(
      verifyInternalSignature({
        secret,
        timestamp,
        signature,
        method: 'GET',
        path: '/internal/health',
        rawBody: '',
        nowSeconds: now,
      }),
    ).toBe(false);
  });

  it('rejects tampered request body', () => {
    const now = 1700000000;
    const { timestamp, signature } = signInternalRequest(
      secret,
      'POST',
      '/internal/jobs/j1/done',
      '{"status":"completed"}',
      String(now),
    );

    expect(
      verifyInternalSignature({
        secret,
        timestamp,
        signature,
        method: 'POST',
        path: '/internal/jobs/j1/done',
        rawBody: '{"status":"failed"}',
        nowSeconds: now,
      }),
    ).toBe(false);
  });
});
