import { createHash, createHmac, timingSafeEqual } from 'crypto';

export const INTERNAL_SIGNATURE_TTL_SECONDS = 60;

export function sha256Hex(payload: string | Buffer): string {
  return createHash('sha256').update(payload).digest('hex');
}

export function buildCanonicalSignatureInput(
  timestamp: string,
  method: string,
  path: string,
  rawBody: string | Buffer = '',
): string {
  const normalizedPath = path.split('?')[0];
  return `${timestamp}.${method.toUpperCase()}.${normalizedPath}.${sha256Hex(rawBody)}`;
}

export function signInternalRequest(
  secret: string,
  method: string,
  path: string,
  rawBody: string | Buffer = '',
  timestamp?: string,
): { timestamp: string; signature: string } {
  const ts = timestamp ?? Math.floor(Date.now() / 1000).toString();
  const canonical = buildCanonicalSignatureInput(ts, method, path, rawBody);
  const signature = createHmac('sha256', secret).update(canonical).digest('hex');
  return { timestamp: ts, signature };
}

export function verifyInternalSignature(params: {
  secret: string;
  timestamp: string | undefined;
  signature: string | undefined;
  method: string;
  path: string;
  rawBody: string | Buffer;
  nowSeconds?: number;
  maxSkewSeconds?: number;
}): boolean {
  const {
    secret,
    timestamp,
    signature,
    method,
    path,
    rawBody,
    nowSeconds = Math.floor(Date.now() / 1000),
    maxSkewSeconds = INTERNAL_SIGNATURE_TTL_SECONDS,
  } = params;

  if (!secret || !timestamp || !signature) {
    return false;
  }

  if (!/^\d+$/.test(timestamp)) {
    return false;
  }

  const parsedTs = Number(timestamp);
  if (!Number.isFinite(parsedTs) || Math.abs(nowSeconds - parsedTs) > maxSkewSeconds) {
    return false;
  }

  const expected = signInternalRequest(secret, method, path, rawBody, timestamp).signature;
  const sigBuf = Buffer.from(signature, 'utf8');
  const expBuf = Buffer.from(expected, 'utf8');
  if (sigBuf.length !== expBuf.length) {
    return false;
  }
  return timingSafeEqual(sigBuf, expBuf);
}
