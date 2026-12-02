// Allowlisted reverse proxy from the Next.js server to the FastAPI backend.
//
// SECURITY INVARIANTS (each enforced here and covered by tests):
//   1. The browser never talks to FastAPI directly and never holds the
//      bearer token. Every proxied request gets "Authorization: Bearer
//      <API_AUTH_TOKEN>" attached HERE, server-side. Any Authorization
//      header arriving from the client is discarded, never forwarded.
//   2. Only paths on the explicit allowlist below are proxied. There is no
//      open-proxy behavior: unknown paths/methods get 404/405 without any
//      upstream request being made.
//   3. The upstream origin comes only from server-side config
//      (API_BASE_URL). Nothing in the request can change where the proxy
//      connects — no arbitrary upstream URLs.
//   4. Path traversal is impossible: each decoded segment must match a
//      strict [a-z0-9_-] charset (ids are digits), so "..", encoded
//      separators, backslashes and NUL bytes are all rejected before the
//      path is ever matched or forwarded. Additionally the allowlist
//      patterns are anchored full-path regexes.
//   5. Requests are authenticated (signed session cookie) and state-changing
//      methods are CSRF-checked (Origin allowlist + SameSite=Lax) before any
//      upstream call.

import { checkCsrf } from "@/lib/server/csrf";
import {
  getServerConfig,
  proxyConfigProblems,
  type BffServerConfig,
} from "@/lib/server/config";
import { getRequestCookie, SESSION_COOKIE_NAME, verifySession } from "@/lib/server/session";

// ── Allowlist ─────────────────────────────────────────────────────────────
// One entry per upstream route the frontend legitimately uses. Numeric
// placeholders are \d+; source names are [a-z0-9_-]+. Anything not listed
// (including /docs, /openapi.json, /health proxies, admin paths, or any
// method not listed) is rejected.

const ID = String.raw`\d+`;
const NAME = String.raw`[a-z0-9_-]+`;

interface Rule {
  method: string;
  pattern: RegExp;
}

function rule(method: string, pattern: string): Rule {
  return { method, pattern: new RegExp(`^${pattern}$`) };
}

const ALLOWLIST: Rule[] = [
  rule("GET", "/relationships"), rule("GET", "/relationships/evidence"),
  rule("GET", "/relationships/watch"),
  rule("GET", `/relationships/campaigns/${ID}`),
  rule("GET", `/relationships/companies/${ID}`),
  ...["research", "refresh", "contacts", "discover", "discover-official"].map(action => rule("POST", `/relationships/companies/${ID}/${action}`)),
  rule("GET", `/relationships/contacts/${ID}`),
  ...["details", "relationship"].map(action => rule("PUT", `/relationships/contacts/${ID}/${action}`)),
  ...["verify", "associate", "drafts", "responses", "followups", "mx"].map(action => rule("POST", `/relationships/contacts/${ID}/${action}`)),
  rule("GET", `/relationships/opportunities/${ID}/contacts`),
  rule("GET", `/relationships/messages/${ID}`), rule("PUT", `/relationships/messages/${ID}`),
  ...["submit", "approve", "ready", "reject"].map(action => rule("POST", `/relationships/messages/${ID}/decision/${action}`)),
  ...["delivery", "manual-sent", "adopt", "reconcile"].map(action => rule("POST", `/relationships/messages/${ID}/${action}`)),
  rule("GET", "/resumes"), rule("POST", "/resumes/upload"),
  rule("GET", "/resumes/github/repositories"), rule("POST", "/resumes/github/inspect"),
  rule("GET", `/resumes/documents/${ID}`), rule("DELETE", `/resumes/documents/${ID}`),
  rule("GET", `/resumes/documents/${ID}/original`), rule("GET", `/resumes/documents/${ID}/audit`),
  rule("PUT", `/resumes/documents/${ID}/retention`), rule("PUT", `/resumes/documents/${ID}/analysis`),
  rule("PUT", `/resumes/documents/${ID}/ai-consent`), rule("POST", `/resumes/documents/${ID}/reconcile`),
  rule("POST", `/resumes/documents/${ID}/evidence`), rule("POST", `/resumes/documents/${ID}/profile-evidence`),
  rule("POST", `/resumes/documents/${ID}/link-evidence`),
  rule("GET", `/resumes/documents/${ID}/match/${ID}`), rule("POST", `/resumes/documents/${ID}/versions`),
  rule("PATCH", `/resumes/claims/${ID}`), rule("POST", `/resumes/questions/${ID}`),
  rule("GET", `/resumes/versions/${ID}`), rule("PATCH", `/resumes/versions/${ID}`),
  ...["approve","restore","export","preview","attach","ai-suggest"].map(action=>rule("POST", `/resumes/versions/${ID}/${action}`)),
  rule("GET", `/resumes/versions/${ID}/compare/${ID}`), rule("GET", `/resumes/exports/${ID}`),
  rule("GET", "/sources"), rule("GET", "/sources/history"),
  rule("PATCH", `/sources/${NAME}`), rule("POST", `/sources/${NAME}/check`),
  rule("GET", "/watchlist"), rule("POST", "/watchlist"), rule("PUT", `/watchlist/${ID}`), rule("POST", `/watchlist/${ID}/check`),
  rule("GET", "/imports"), rule("GET", "/imports/template"), rule("POST", "/imports/preview"),
  rule("GET", `/imports/${ID}`), rule("PUT", `/imports/${ID}`), rule("POST", `/imports/${ID}/confirm`),
  rule("GET", `/source-references/${ID}`), rule("GET", "/duplicate-review"), rule("POST", `/duplicate-review/${ID}`),
  rule("GET", "/preferences"),
  rule("PUT", "/preferences"),
  rule("GET", "/departments"),
  rule("GET", "/internships"),
  rule("GET", "/internships/dashboard"),
  rule("GET", `/internships/${ID}`),
  rule("PATCH", `/internships/${ID}`),
  rule("POST", "/internships/import-url"),
  rule("POST", "/internships/import-csv"),
  rule("POST", `/internships/${ID}/reverify`),
  // Profiles
  rule("GET", "/profiles"),
  rule("POST", "/profiles"),
  rule("GET", `/profiles/${ID}`),
  rule("PATCH", `/profiles/${ID}`),
  rule("DELETE", `/profiles/${ID}`),

  // Companies
  rule("GET", "/companies"),
  rule("POST", "/companies"),
  rule("GET", `/companies/${ID}`),
  rule("PATCH", `/companies/${ID}`),
  rule("DELETE", `/companies/${ID}`),
  rule("GET", `/companies/${ID}/leads`),
  rule("GET", `/companies/${ID}/opportunities`),

  // Leads
  rule("GET", "/leads"),
  rule("POST", "/leads"),
  rule("GET", `/leads/${ID}`),
  rule("PATCH", `/leads/${ID}`),
  rule("DELETE", `/leads/${ID}`),
  rule("GET", `/leads/${ID}/opportunities`),

  // Opportunities
  rule("GET", "/opportunities"),
  rule("POST", "/opportunities"),
  rule("GET", `/opportunities/${ID}`),
  rule("PATCH", `/opportunities/${ID}`),
  rule("DELETE", `/opportunities/${ID}`),
  rule("GET", `/opportunities/${ID}/triage`),
  rule("GET", "/opportunities/planning"),
  rule("GET", "/opportunities/planning/overview"),
  rule("GET", "/opportunities/planning/enriched"),

  // Matching
  rule("GET", `/matching/profiles/${ID}/opportunities/${ID}`),
  rule("GET", `/matching/profiles/${ID}/opportunities/${ID}/insight`),
  rule("GET", `/matching/profiles/${ID}/ranked`),

  // Discovery
  rule("GET", "/discovery/sources"),
  rule("GET", "/discovery/sources/metadata"),
  rule("GET", "/discovery/health"),
  rule("GET", `/discovery/sources/${NAME}/metadata`),
  rule("GET", `/discovery/sources/${NAME}/preview`),
  rule("POST", "/discovery/run"),
  rule("POST", `/discovery/run/${NAME}`),

  // Outreach / drafts
  rule("GET", "/outreach/drafts"),
  rule("POST", "/outreach/drafts"),
  rule("GET", `/outreach/drafts/${ID}`),
  rule("PATCH", `/outreach/drafts/${ID}`),
  rule("POST", `/outreach/drafts/${ID}/submit`),
  rule("POST", `/outreach/drafts/${ID}/approve`),
  rule("POST", `/outreach/drafts/${ID}/ready`),
  rule("POST", `/outreach/drafts/${ID}/send`),
  rule("POST", `/outreach/drafts/${ID}/reject`),

  // Follow-ups
  rule("GET", "/follow-ups"),
  rule("POST", "/follow-ups"),
  rule("GET", `/follow-ups/${ID}`),
  rule("PATCH", `/follow-ups/${ID}`),
  rule("POST", `/follow-ups/${ID}/mark-due`),
  rule("POST", `/follow-ups/${ID}/submit`),
  rule("POST", `/follow-ups/${ID}/approve`),
  rule("POST", `/follow-ups/${ID}/ready`),
  rule("POST", `/follow-ups/${ID}/complete`),
  rule("POST", `/follow-ups/${ID}/cancel`),

  // Campaigns
  rule("GET", "/campaigns"),
  rule("POST", "/campaigns"),
  rule("GET", `/campaigns/${ID}`),
  rule("PATCH", `/campaigns/${ID}`),
  rule("POST", `/campaigns/${ID}/activate`),
  rule("POST", `/campaigns/${ID}/pause`),
  rule("POST", `/campaigns/${ID}/complete`),
  rule("POST", `/campaigns/${ID}/archive`),
  rule("GET", `/campaigns/${ID}/opportunities`),
  rule("POST", `/campaigns/${ID}/opportunities/${ID}`),
  rule("DELETE", `/campaigns/${ID}/opportunities/${ID}`),
  rule("GET", `/campaigns/${ID}/summary`),
  rule("GET", `/campaigns/${ID}/enhanced-summary`),
  rule("GET", `/campaigns/${ID}/planning`),
  rule("GET", `/campaigns/${ID}/action-summary`),

  // Applications
  rule("GET", "/application-workspace"),
  rule("POST", `/application-workspace/prepare/${ID}`),
  rule("GET", `/application-workspace/${ID}`),
  rule("PUT", `/application-workspace/${ID}`),
  ...["form", "generate", "review", "approve", "handoff", "receipt", "reminders"].map(action => rule("POST", `/application-workspace/${ID}/${action}`)),
  rule("GET", `/application-workspace/${ID}/letter/(pdf|docx)`),
  rule("GET", "/applications"),
  rule("POST", "/applications"),
  rule("GET", `/applications/${ID}`),
  rule("PATCH", `/applications/${ID}`),
  rule("GET", `/applications/${ID}/timeline`),
  rule("GET", `/applications/${ID}/transitions`),
  rule("POST", `/applications/${ID}/ready`),
  rule("POST", `/applications/${ID}/apply`),
  rule("POST", `/applications/${ID}/assessment`),
  rule("POST", `/applications/${ID}/interview`),
  rule("POST", `/applications/${ID}/final_round`),
  rule("POST", `/applications/${ID}/offer`),
  rule("POST", `/applications/${ID}/accept`),
  rule("POST", `/applications/${ID}/reject`),
  rule("POST", `/applications/${ID}/withdraw`),
  rule("GET", "/applications/analytics/summary"),

  // Actions
  rule("GET", "/actions"),
  rule("GET", "/actions/summary"),
  rule("GET", `/actions/${ID}`),
  rule("POST", "/actions/generate"),
  rule("POST", `/actions/${ID}/complete`),
  rule("POST", `/actions/${ID}/dismiss`),
  rule("POST", `/actions/${ID}/start`),

  // Analytics
  rule("GET", "/analytics/overview"),
  rule("GET", `/analytics/campaigns/${ID}`),

  // Automation
  rule("POST", "/automation/run"),
  rule("GET", "/automation/status"),
  rule("GET", "/automation/runs"),
  rule("GET", `/automation/runs/${NAME}`),
  rule("GET", "/automation/config"),
  rule("PATCH", "/automation/config"),

  // Notifications
  rule("GET", "/notifications"),
  rule("GET", "/notifications/unread-count"),
  rule("POST", `/notifications/${ID}/read`),
  rule("POST", `/notifications/${ID}/dismiss`),
  rule("POST", `/notifications/${ID}/snooze`),
  rule("POST", "/notifications/read-all"),
  rule("POST", "/notifications/sync"),

  // Dashboard
  rule("GET", "/dashboard/overview"),

  // Exports
  rule("GET", "/exports/opportunities.xlsx"),
];

export type ProxyDecision =
  | { allowed: true }
  | { allowed: false; status: 400 | 404 | 405; detail: string };

// ── Path validation + allowlist matching ─────────────────────────────────

const SEGMENT_RE = /^[a-z0-9_.-]+$/i;

export function checkProxyPath(
  method: string,
  segments: string[],
): ProxyDecision {
  if (segments.length === 0) {
    return { allowed: false, status: 404, detail: "Not found." };
  }
  // Charset validation makes traversal structurally impossible: dots are
  // allowed only inside segments (for "opportunities.xlsx"), but the exact
  // segments "." and ".." are rejected outright, as are "/" or "\" inside
  // a segment, percent-encoded bytes, and NULs. Note the segments arrive
  // already URL-decoded from the framework, so "%2e%2e" can only appear
  // decoded as ".." — which is rejected here — never re-encoded.
  for (const segment of segments) {
    if (
      !SEGMENT_RE.test(segment) ||
      segment === "." ||
      segment === ".."
    ) {
      return {
        allowed: false,
        status: 400,
        detail: "Invalid path segment.",
      };
    }
  }
  const path = "/" + segments.join("/");
  const upper = method.toUpperCase();
  const pathExists = ALLOWLIST.some((r) => r.pattern.test(path));
  if (!pathExists) {
    return { allowed: false, status: 404, detail: "Not found." };
  }
  const methodAllowed = ALLOWLIST.some(
    (r) => r.method === upper && r.pattern.test(path),
  );
  if (!methodAllowed) {
    return {
      allowed: false,
      status: 405,
      detail: `Method ${upper} is not allowed for this path.`,
    };
  }
  return { allowed: true };
}

// ── JSON error helper ─────────────────────────────────────────────────────

export function jsonResponse(status: number, detail: string): Response {
  return new Response(JSON.stringify({ detail }), {
    status,
    headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
  });
}

// ── Main proxy handler ────────────────────────────────────────────────────

// Upstream timeout comes from server config (BFF_UPSTREAM_TIMEOUT_SECONDS,
// default 180s) so long-running endpoints — notably POST /automation/run,
// which performs up to 3 external HTTP fetches — are not cut off
// mid-flight while the server continues working.

export async function handleBffProxy(
  request: Request,
  rawSegments: string[],
): Promise<Response> {
  const method = request.method.toUpperCase();

  // 4. Path validation + allowlist (before any auth work — cheap reject).
  const decision = checkProxyPath(method, rawSegments);
  if (!decision.allowed) {
    return jsonResponse(decision.status, decision.detail);
  }

  const cfg = getServerConfig();

  // 5. Session authentication: HttpOnly cookie, HMAC-verified, expiry
  //    checked. Missing/invalid/expired → 401. Never forwards anything.
  const cookieValue = getRequestCookie(request, SESSION_COOKIE_NAME);
  const session = cfg.sessionSecret
    ? verifySession(cfg.sessionSecret, cookieValue)
    : ({ ok: false as const, reason: "malformed" as const });
  if (!session.ok) {
    return jsonResponse(401, "Not signed in or session expired.");
  }

  // 5. CSRF on state-changing methods.
  const csrf = checkCsrf(method, request.headers, cfg.allowedOrigins);
  if (!csrf.ok) {
    return jsonResponse(403, csrf.detail);
  }

  // 6. Fail closed on missing server configuration.
  const problems = proxyConfigProblems(cfg);
  if (problems.length > 0) {
    return jsonResponse(
      503,
      `Authentication is not configured on this server. ${problems.join("; ")}. Set the server-side environment variables and restart.`,
    );
  }

  return forward(request, method, rawSegments, cfg);
}

async function forward(
  request: Request,
  method: string,
  segments: string[],
  cfg: BffServerConfig,
): Promise<Response> {
  // 3. Upstream origin is server config only. The path is already proven
  //    safe (charset-restricted, allowlisted), so simple joining cannot
  //    produce a scheme-relative or absolute URL.
  const upstreamUrl = new URL(
    segments.join("/") ? `/${segments.join("/")}` : "/",
    `${cfg.apiBaseUrl}/`,
  );

  // Preserve the original query string verbatim (validated upstream).
  const originalUrl = new URL(request.url);
  upstreamUrl.search = originalUrl.search;

  // Build headers from scratch: the server-side bearer token, plus only
  // Content-Type when there is a body. Client-supplied Authorization,
  // Cookie and other headers are never forwarded upstream.
  const headers: Record<string, string> = {
    Authorization: `Bearer ${cfg.apiAuthToken}`,
  };
  const contentType = request.headers.get("content-type");
  if (contentType) headers["Content-Type"] = contentType;

  const hasBody = method !== "GET" && method !== "HEAD";
  let body: ArrayBuffer | undefined;
  if (hasBody) {
    if (["resumes", "application-workspace", "relationships"].includes(segments[0])) {
      const limit = segments[0] === "resumes" ? 11 * 1024 * 1024 : segments[2] === "form" ? 2304 * 1024 : 768 * 1024;
      if (Number(request.headers.get("content-length")) > limit) return jsonResponse(413,"Request exceeds upload limit.");
      const reader=request.body?.getReader();const chunks:Uint8Array[]=[];let size=0;
      if(reader) { while(true) { const chunk=await reader.read();if(chunk.done)break;size+=chunk.value.byteLength;if(size>limit){await reader.cancel();return jsonResponse(413,"Request exceeds upload limit.");}chunks.push(chunk.value); } }
      const data=new Uint8Array(size);let offset=0;for(const chunk of chunks){data.set(chunk,offset);offset+=chunk.byteLength;}body=data.buffer;
    } else body = await request.arrayBuffer();
  }

  let upstream: Response;
  try {
    upstream = await fetch(upstreamUrl, {
      method,
      headers,
      body,
      cache: "no-store",
      redirect: "manual", // never auto-follow upstream redirects
      signal: AbortSignal.timeout(cfg.upstreamTimeoutMs),
    });
  } catch {
    return jsonResponse(502, "Upstream API is unreachable.");
  }

  // Pass through status and body; forward only safe response headers.
  const outHeaders = new Headers({ "Cache-Control": "no-store" });
  const upstreamType = upstream.headers.get("content-type");
  if (upstreamType) outHeaders.set("Content-Type", upstreamType);
  const disposition = upstream.headers.get("content-disposition");
  if (disposition) outHeaders.set("Content-Disposition", disposition);
  if (segments[0] === "resumes") {
    outHeaders.set("X-Content-Type-Options","nosniff");
    const pages=upstream.headers.get("x-page-count");if(pages)outHeaders.set("X-Page-Count",pages);
    if(segments.at(-1)==="original")outHeaders.set("Content-Security-Policy","sandbox; default-src 'none'");
  }

  const responseBody =
    method === "HEAD" ? null : await upstream.arrayBuffer();

  return new Response(responseBody, {
    status: upstream.status,
    headers: outHeaders,
  });
}
