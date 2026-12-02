// The signed cookie must refer to a session issued by this BFF process.
// Use globalThis so separately bundled routes share the same local store.
import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";

export const SESSION_COOKIE_NAME = "oppo_session";
const VERSION = "v2";
const state = globalThis as typeof globalThis & {
  opportunityOsSessions?: Map<string, number>;
};
const activeSessions = (state.opportunityOsSessions ??= new Map<string, number>());

export function signSession(
  secret: string,
  ttlSeconds: number,
  nowMs: number = Date.now(),
): string {
  const now = Math.floor(nowMs / 1000);
  for (const [id, expiresAt] of activeSessions) {
    if (expiresAt <= now) activeSessions.delete(id);
  }
  const exp = now + ttlSeconds;
  const id = randomBytes(16).toString("base64url");
  const payload = `${VERSION}.${exp}.${id}`;
  const sig = createHmac("sha256", secret).update(payload).digest("base64url");
  activeSessions.set(id, exp);
  return `${payload}.${sig}`;
}

export type SessionVerify =
  | { ok: true; expiresAt: number; id: string }
  | { ok: false; reason: "malformed" | "bad-version" | "bad-signature" | "expired" | "inactive" };

export function verifySession(
  secret: string,
  value: string | null | undefined,
  nowMs: number = Date.now(),
): SessionVerify {
  if (!value) return { ok: false, reason: "malformed" };
  const parts = value.split(".");
  if (parts.length !== 4) return { ok: false, reason: "malformed" };
  const [version, expRaw, id, sig] = parts;
  if (version !== VERSION) return { ok: false, reason: "bad-version" };
  if (!/^\d{1,12}$/.test(expRaw)) return { ok: false, reason: "malformed" };
  if (!/^[A-Za-z0-9_-]{22}$/.test(id) || !/^[A-Za-z0-9_-]{43}$/.test(sig)) {
    return { ok: false, reason: "malformed" };
  }

  const expected = createHmac("sha256", secret)
    .update(`${VERSION}.${expRaw}.${id}`)
    .digest();
  const actual = Buffer.from(sig, "base64url");
  if (actual.length !== expected.length || !timingSafeEqual(actual, expected)) {
    return { ok: false, reason: "bad-signature" };
  }
  const exp = Number(expRaw);
  if (exp <= Math.floor(nowMs / 1000)) return { ok: false, reason: "expired" };
  if (activeSessions.get(id) !== exp) return { ok: false, reason: "inactive" };
  return { ok: true, expiresAt: exp, id };
}

export function revokeSession(secret: string, value: string | undefined): void {
  const session = verifySession(secret, value);
  if (session.ok) activeSessions.delete(session.id);
}

/** Set-Cookie header for a live session. HttpOnly + SameSite=Lax always. */
export function sessionCookieHeader(
  value: string,
  maxAgeSeconds: number,
  secure: boolean,
): string {
  return [
    `${SESSION_COOKIE_NAME}=${value}`,
    "Path=/",
    "HttpOnly",
    "SameSite=Lax",
    `Max-Age=${Math.floor(maxAgeSeconds)}`,
    ...(secure ? ["Secure"] : []),
  ].join("; ");
}

/** Set-Cookie header that deletes the session cookie (logout). */
export function clearSessionCookieHeader(secure: boolean): string {
  return [
    `${SESSION_COOKIE_NAME}=`,
    "Path=/",
    "HttpOnly",
    "SameSite=Lax",
    "Max-Age=0",
    ...(secure ? ["Secure"] : []),
  ].join("; ");
}

/** Read a cookie from a standard Request's Cookie header (server-side). */
export function getRequestCookie(
  request: Request,
  name: string,
): string | undefined {
  const header = request.headers.get("cookie");
  if (!header) return undefined;
  for (const pair of header.split(";")) {
    const eq = pair.indexOf("=");
    if (eq === -1) continue;
    if (pair.slice(0, eq).trim() === name) {
      return pair.slice(eq + 1).trim();
    }
  }
  return undefined;
}
