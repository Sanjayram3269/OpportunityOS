// Stateless, HMAC-signed session cookies for the BFF.
//
// Cookie value format:  v1.<expiry-unix-seconds>.<base64url(hmac)>
// The HMAC covers "v1.<expiry>" with SESSION_SECRET (HMAC-SHA256), so the
// value cannot be forged or its expiry extended without the secret.
// Verification uses constant-time comparison. There is no server-side
// session store: rotating SESSION_SECRET invalidates every session at once
// (that is the revocation mechanism — see DEPLOY.md).

import { createHmac, timingSafeEqual } from "node:crypto";

export const SESSION_COOKIE_NAME = "oppo_session";
const VERSION = "v1";

export function signSession(
  secret: string,
  ttlSeconds: number,
  nowMs: number = Date.now(),
): string {
  const exp = Math.floor(nowMs / 1000) + ttlSeconds;
  const payload = `${VERSION}.${exp}`;
  const sig = createHmac("sha256", secret).update(payload).digest("base64url");
  return `${payload}.${sig}`;
}

export type SessionVerify =
  | { ok: true; expiresAt: number }
  | { ok: false; reason: "malformed" | "bad-version" | "bad-signature" | "expired" };

export function verifySession(
  secret: string,
  value: string | null | undefined,
  nowMs: number = Date.now(),
): SessionVerify {
  if (!value) return { ok: false, reason: "malformed" };
  const parts = value.split(".");
  if (parts.length !== 3) return { ok: false, reason: "malformed" };
  const [version, expRaw, sig] = parts;
  if (version !== VERSION) return { ok: false, reason: "bad-version" };
  if (!/^\d{1,12}$/.test(expRaw)) return { ok: false, reason: "malformed" };
  if (!/^[A-Za-z0-9_-]{10,128}$/.test(sig)) return { ok: false, reason: "malformed" };

  const expected = createHmac("sha256", secret)
    .update(`${VERSION}.${expRaw}`)
    .digest();
  const actual = Buffer.from(sig, "base64url");
  if (actual.length !== expected.length || !timingSafeEqual(actual, expected)) {
    return { ok: false, reason: "bad-signature" };
  }
  const exp = Number(expRaw);
  if (exp <= Math.floor(nowMs / 1000)) return { ok: false, reason: "expired" };
  return { ok: true, expiresAt: exp };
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
