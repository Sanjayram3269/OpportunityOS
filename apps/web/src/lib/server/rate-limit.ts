// Coarse, in-memory rate limiting for the login endpoint.
//
// Fixed window per client key (X-Forwarded-First-Hop or "no-ip"): after
// MAX_FAILURES wrong tokens within WINDOW_MS, further attempts get 429
// until the window elapses. State is per-process and resets on restart —
// this slows online guessing; it is NOT a substitute for network-level
// protection (see DEPLOY.md threat model).

const MAX_FAILURES = 5;
const WINDOW_MS = 15 * 60 * 1000;

interface Bucket {
  failures: number;
  windowStart: number;
}

const buckets = new Map<string, Bucket>();

export function loginRateLimitKey(request: Request): string {
  const xff = request.headers.get("x-forwarded-for");
  if (xff) {
    const first = xff.split(",")[0]?.trim();
    if (first) return first;
  }
  return "no-ip";
}

export function isLoginThrottled(
  key: string,
  nowMs: number = Date.now(),
): boolean {
  const bucket = buckets.get(key);
  if (!bucket) return false;
  if (nowMs - bucket.windowStart > WINDOW_MS) {
    buckets.delete(key);
    return false;
  }
  return bucket.failures >= MAX_FAILURES;
}

export function recordLoginFailure(
  key: string,
  nowMs: number = Date.now(),
): void {
  const bucket = buckets.get(key);
  if (!bucket || nowMs - bucket.windowStart > WINDOW_MS) {
    buckets.set(key, { failures: 1, windowStart: nowMs });
    return;
  }
  bucket.failures += 1;
}

export function clearLoginFailures(key: string): void {
  buckets.delete(key);
}

/** Test helper: forget all rate-limit state. */
export function resetLoginRateLimit(): void {
  buckets.clear();
}
