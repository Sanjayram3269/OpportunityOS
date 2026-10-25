// GET /api/auth/session — report whether the caller holds a valid session.
//
// Returns { authenticated: boolean, expires_at?: string }. Never leaks the
// session secret or the upstream token. The login page and the app shell
// use this to decide whether to show the sign-in form or redirect.

import { getServerConfig } from "@/lib/server/config";
import {
  getRequestCookie,
  SESSION_COOKIE_NAME,
  verifySession,
} from "@/lib/server/session";

// Session validity changes at runtime (login/logout/expiry) — never cache.
export const dynamic = "force-dynamic";

export async function GET(request: Request): Promise<Response> {
  const cfg = getServerConfig();
  const cookieValue = getRequestCookie(request, SESSION_COOKIE_NAME);

  const session = cfg.sessionSecret
    ? verifySession(cfg.sessionSecret, cookieValue)
    : { ok: false as const, reason: "malformed" as const };

  const body = session.ok
    ? {
        authenticated: true,
        expires_at: new Date(session.expiresAt * 1000).toISOString(),
      }
    : { authenticated: false };

  return new Response(JSON.stringify(body), {
    status: 200,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "no-store",
    },
  });
}
