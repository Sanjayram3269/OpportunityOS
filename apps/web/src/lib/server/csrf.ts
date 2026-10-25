// CSRF defense for the BFF.
//
// Two independent layers protect state-changing requests:
//   1. The session cookie is SameSite=Lax, so browsers do not attach it to
//      cross-site state-changing requests at all.
//   2. Every state-changing request must carry an Origin header that is on
//      the configured allowlist (and a non-cross-site Sec-Fetch-Site when
//      the browser sends one). Requests without an Origin header are
//      rejected — real browsers always send Origin on POST/PATCH/DELETE,
//      including same-origin ones.
// Safe methods (GET/HEAD/OPTIONS) skip the check: they never change state,
// and the BFF proxies only to allowlisted read paths for them.

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

export type CsrfResult = { ok: true } | { ok: false; detail: string };

export function checkCsrf(
  method: string,
  headers: Headers,
  allowedOrigins: string[],
): CsrfResult {
  if (SAFE_METHODS.has(method.toUpperCase())) return { ok: true };

  const site = headers.get("sec-fetch-site");
  if (site && site !== "same-origin" && site !== "none") {
    return { ok: false, detail: "Cross-site request blocked." };
  }

  const origin = headers.get("origin");
  if (!origin) {
    return {
      ok: false,
      detail: "Missing Origin header on a state-changing request.",
    };
  }
  const normalized = origin.trim().replace(/\/+$/, "");
  if (!allowedOrigins.includes(normalized)) {
    return { ok: false, detail: "Origin is not allowed." };
  }
  return { ok: true };
}
