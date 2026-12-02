// Revoke the submitted session and clear its browser cookie.

import { checkCsrf } from "@/lib/server/csrf";
import { getServerConfig } from "@/lib/server/config";
import {
  clearSessionCookieHeader,
  getRequestCookie,
  revokeSession,
  SESSION_COOKIE_NAME,
} from "@/lib/server/session";
import { jsonResponse } from "@/lib/server/proxy";

export async function POST(request: Request): Promise<Response> {
  const cfg = getServerConfig();

  const csrf = checkCsrf(request.method, request.headers, cfg.allowedOrigins);
  if (!csrf.ok) {
    return jsonResponse(403, csrf.detail);
  }

  if (cfg.sessionSecret) {
    revokeSession(cfg.sessionSecret, getRequestCookie(request, SESSION_COOKIE_NAME));
  }

  return new Response(JSON.stringify({ ok: true }), {
    status: 200,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "no-store",
      "Set-Cookie": clearSessionCookieHeader(cfg.cookieSecure),
    },
  });
}
