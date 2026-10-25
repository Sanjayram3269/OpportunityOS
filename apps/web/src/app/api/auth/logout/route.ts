// POST /api/auth/logout — invalidate the session by clearing the cookie.
//
// The cookie is stateless (HMAC-signed), so logout deletes it from the
// browser. Because clearing requires only the browser to drop the cookie,
// this endpoint is CSRF-checked like any other state-changing route and is
// idempotent: it always succeeds.

import { checkCsrf } from "@/lib/server/csrf";
import { getServerConfig } from "@/lib/server/config";
import { clearSessionCookieHeader } from "@/lib/server/session";
import { jsonResponse } from "@/lib/server/proxy";

export async function POST(request: Request): Promise<Response> {
  const cfg = getServerConfig();

  const csrf = checkCsrf(request.method, request.headers, cfg.allowedOrigins);
  if (!csrf.ok) {
    return jsonResponse(403, csrf.detail);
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
