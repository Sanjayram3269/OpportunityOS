// POST /api/auth/login — exchange the server-side sign-in token for a
// signed, HttpOnly session cookie.
//
// The submitted token is compared in constant time against BFF_LOGIN_TOKEN
// (server-only). It is never logged, echoed, or stored. Missing server
// configuration fails closed with a 503 — there is no fallback token or
// secret anywhere in the codebase.

import { createHash, timingSafeEqual } from "node:crypto";
import { checkCsrf } from "@/lib/server/csrf";
import { getServerConfig, loginConfigProblems } from "@/lib/server/config";
import {
  isLoginThrottled,
  loginRateLimitKey,
  recordLoginFailure,
  clearLoginFailures,
} from "@/lib/server/rate-limit";
import { sessionCookieHeader, signSession } from "@/lib/server/session";
import { jsonResponse } from "@/lib/server/proxy";

function constantTimeEquals(a: string, b: string): boolean {
  // Hash both sides so lengths always match, then compare in constant time.
  const ha = createHash("sha256").update(a, "utf8").digest();
  const hb = createHash("sha256").update(b, "utf8").digest();
  return timingSafeEqual(ha, hb);
}

export async function POST(request: Request): Promise<Response> {
  const cfg = getServerConfig();

  // Fail closed on missing configuration first (no hardcoded fallbacks) so
  // operators get the actionable 503 rather than a generic CSRF 403 when
  // BFF_ALLOWED_ORIGINS itself is unset.
  const problems = loginConfigProblems(cfg);
  if (problems.length > 0) {
    return jsonResponse(
      503,
      `Sign-in is not configured on this server. ${problems.join("; ")}. Set the server-side environment variables and restart.`,
    );
  }

  // CSRF: a cross-site page must not be able to drive login attempts.
  const csrf = checkCsrf(request.method, request.headers, cfg.allowedOrigins);
  if (!csrf.ok) {
    return jsonResponse(403, csrf.detail);
  }

  const rateKey = loginRateLimitKey(request);
  if (isLoginThrottled(rateKey)) {
    return jsonResponse(
      429,
      "Too many failed sign-in attempts. Try again later.",
    );
  }

  let submitted: unknown;
  try {
    ({ token: submitted } = await request.json());
  } catch {
    return jsonResponse(400, "Request body must be JSON.");
  }
  if (typeof submitted !== "string" || submitted.length === 0) {
    return jsonResponse(400, "Missing sign-in token.");
  }

  if (!constantTimeEquals(submitted, cfg.loginToken)) {
    recordLoginFailure(rateKey);
    return jsonResponse(401, "Invalid sign-in token.");
  }

  clearLoginFailures(rateKey);

  const value = signSession(cfg.sessionSecret, cfg.sessionTtlSeconds);
  const expiresAt = new Date(Date.now() + cfg.sessionTtlSeconds * 1000);

  return new Response(JSON.stringify({ ok: true, expires_at: expiresAt.toISOString() }), {
    status: 200,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "no-store",
      "Set-Cookie": sessionCookieHeader(
        value,
        cfg.sessionTtlSeconds,
        cfg.cookieSecure,
      ),
    },
  });
}
