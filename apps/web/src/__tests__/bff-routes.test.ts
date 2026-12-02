// Route-level tests for the BFF auth endpoints and the allowlisted proxy.
//
// These call the actual route handler functions (no HTTP server needed)
// with synthetic Requests, and stub the upstream `fetch` to observe what
// the BFF sends toward FastAPI. Covered: login/setup, cookie flags,
// session expiry, logout, CSRF rejection, unauthorized requests, proxy
// allowlisting, path traversal, header hygiene, and fail-closed config.

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";

import { POST as loginPost } from "@/app/api/auth/login/route";
import { POST as logoutPost } from "@/app/api/auth/logout/route";
import { GET as sessionGet } from "@/app/api/auth/session/route";
import { GET as bffGet, POST as bffPost, PATCH as bffPatch, PUT as bffPut } from "@/app/api/bff/[...path]/route";
import { signSession } from "@/lib/server/session";
import { resetLoginRateLimit } from "@/lib/server/rate-limit";
import { SESSION_COOKIE_NAME } from "@/lib/server/session";

const SECRET = "test-session-secret-0123456789abcdef";
const LOGIN_TOKEN = "test-login-token-1234567890";
const API_TOKEN = "test-upstream-api-token-abcdef";

const ENV_KEYS = [
  "SESSION_SECRET",
  "BFF_LOGIN_TOKEN",
  "API_AUTH_TOKEN",
  "API_BASE_URL",
  "BFF_ALLOWED_ORIGINS",
  "SESSION_TTL_HOURS",
] as const;

let savedEnv: Record<string, string | undefined>;

function setTestEnv(): void {
  process.env.SESSION_SECRET = SECRET;
  process.env.BFF_LOGIN_TOKEN = LOGIN_TOKEN;
  process.env.API_AUTH_TOKEN = API_TOKEN;
  process.env.API_BASE_URL = "http://api.internal.test:8000";
  process.env.BFF_ALLOWED_ORIGINS = "http://localhost:3000";
  process.env.SESSION_TTL_HOURS = "12";
}

beforeEach(() => {
  savedEnv = {};
  for (const key of ENV_KEYS) savedEnv[key] = process.env[key];
  setTestEnv();
  resetLoginRateLimit();
});

afterEach(() => {
  for (const key of ENV_KEYS) {
    if (savedEnv[key] === undefined) delete process.env[key];
    else process.env[key] = savedEnv[key];
  }
  vi.unstubAllGlobals();
});

function ctx(path: string[]) {
  return { params: Promise.resolve({ path }) };
}

// process.env.NODE_ENV is typed read-only; tests need to flip it to
// exercise the production Secure-cookie path.
function setNodeEnv(value: string): void {
  (process.env as Record<string, string | undefined>).NODE_ENV = value;
}

function cookieHeader(value: string): string {
  return `${SESSION_COOKIE_NAME}=${value}`;
}

it("forwards authenticated preference PUT requests and enforces CSRF", async () => {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({minimum_monthly_inr: 10000}), {status: 200, headers: {"Content-Type": "application/json"}}));
  vi.stubGlobal("fetch", fetch);
  const headers = {Cookie: cookieHeader(signSession(SECRET, 3600)), Origin: "http://localhost:3000", "Content-Type": "application/json"};
  const response = await bffPut(new Request("http://localhost:3000/api/bff/preferences", {method: "PUT", headers, body: JSON.stringify({minimum_monthly_inr: 10000})}), ctx(["preferences"]));
  expect(response.status).toBe(200);
  expect(fetch).toHaveBeenCalledWith(expect.any(URL), expect.objectContaining({method: "PUT"}));
  const denied = await bffPut(new Request("http://localhost:3000/api/bff/preferences", {method: "PUT", headers: {...headers, Origin: "https://unrelated.invalid"}, body: "{}"}), ctx(["preferences"]));
  expect(denied.status).toBe(403);
  expect(fetch).toHaveBeenCalledTimes(1);
});

async function login(token: string, origin = "http://localhost:3000") {
  return loginPost(
    new Request("http://localhost:3000/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json", origin },
      body: JSON.stringify({ token }),
    }),
  );
}

// ── Login / setup ─────────────────────────────────────────────────────────

describe("POST /api/auth/login", () => {
  it("issues an HttpOnly, SameSite=Lax session cookie on success", async () => {
    const res = await login(LOGIN_TOKEN);
    expect(res.status).toBe(200);
    const setCookie = res.headers.get("set-cookie");
    expect(setCookie).toBeTruthy();
    expect(setCookie?.startsWith(`${SESSION_COOKIE_NAME}=v2.`)).toBe(true);
    expect(setCookie).toContain("HttpOnly");
    expect(setCookie).toContain("SameSite=Lax");
    expect(setCookie).toContain("Path=/");
    expect(setCookie).toContain("Max-Age=43200"); // 12h
    // Not production in tests → no Secure; production flag tested below.
    expect(setCookie).not.toContain("Secure");
    const body = await res.json();
    expect(body.ok).toBe(true);
    // The response must never echo the submitted or expected token.
    expect(JSON.stringify(body)).not.toContain(LOGIN_TOKEN);
  });

  it("adds Secure when NODE_ENV=production", async () => {
    const prev = process.env.NODE_ENV;
    setNodeEnv("production");
    try {
      const res = await login(LOGIN_TOKEN);
      expect(res.status).toBe(200);
      expect(res.headers.get("set-cookie")).toContain("Secure");
    } finally {
      if (prev === undefined) {
        delete (process.env as Record<string, string | undefined>).NODE_ENV;
      } else {
        setNodeEnv(prev);
      }
    }
  });

  it("rejects a wrong token with 401 and does not leak which part failed", async () => {
    const res = await login("wrong-token-aaaaaaaaaa");
    expect(res.status).toBe(401);
    const body = await res.json();
    expect(body.detail).toBe("Invalid sign-in token.");
    expect(res.headers.get("set-cookie")).toBeNull();
  });

  it("rejects an empty token with 400", async () => {
    const res = await login("");
    expect(res.status).toBe(400);
  });

  it("rejects a non-JSON body with 400", async () => {
    const res = await loginPost(
      new Request("http://localhost:3000/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json", origin: "http://localhost:3000" },
        body: "not-json",
      }),
    );
    expect(res.status).toBe(400);
  });

  it("fails closed (503) when BFF_LOGIN_TOKEN is not configured", async () => {
    delete process.env.BFF_LOGIN_TOKEN;
    const res = await login(LOGIN_TOKEN);
    expect(res.status).toBe(503);
    const body = await res.json();
    expect(body.detail).toContain("BFF_LOGIN_TOKEN");
    expect(res.headers.get("set-cookie")).toBeNull();
  });

  it("fails closed (503) when SESSION_SECRET is missing or too short", async () => {
    process.env.SESSION_SECRET = "short";
    const res = await login(LOGIN_TOKEN);
    expect(res.status).toBe(503);
    const body = await res.json();
    expect(body.detail).toContain("SESSION_SECRET");
  });

  it("fails closed (503) in production without BFF_ALLOWED_ORIGINS", async () => {
    const prev = process.env.NODE_ENV;
    setNodeEnv("production");
    delete process.env.BFF_ALLOWED_ORIGINS;
    try {
      const res = await login(LOGIN_TOKEN);
      expect(res.status).toBe(503);
      const body = await res.json();
      expect(body.detail).toContain("BFF_ALLOWED_ORIGINS");
    } finally {
      if (prev === undefined) {
        delete (process.env as Record<string, string | undefined>).NODE_ENV;
      } else {
        setNodeEnv(prev);
      }
    }
  });

  it("rate-limits repeated failures (5 per window)", async () => {
    for (let i = 0; i < 5; i++) {
      const res = await login("wrong-token-aaaaaaaaaa");
      expect(res.status).toBe(401);
    }
    // 6th attempt is throttled even with the CORRECT token.
    const res = await login(LOGIN_TOKEN);
    expect(res.status).toBe(429);
  });

  it("rejects cross-site login attempts (CSRF)", async () => {
    const res = await login(LOGIN_TOKEN, "https://evil.example");
    expect(res.status).toBe(403);
    const body = await res.json();
    expect(body.detail).toContain("Origin");
  });

  it("rejects login attempts with no Origin header", async () => {
    const res = await loginPost(
      new Request("http://localhost:3000/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: LOGIN_TOKEN }),
      }),
    );
    expect(res.status).toBe(403);
  });
});

// ── Session status ────────────────────────────────────────────────────────

describe("GET /api/auth/session", () => {
  it("reports unauthenticated without a cookie", async () => {
    const res = await sessionGet(
      new Request("http://localhost:3000/api/auth/session"),
    );
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ authenticated: false });
  });

  it("reports authenticated for a valid cookie", async () => {
    const value = signSession(SECRET, 3600);
    const res = await sessionGet(
      new Request("http://localhost:3000/api/auth/session", {
        headers: { cookie: cookieHeader(value) },
      }),
    );
    const body = await res.json();
    expect(body.authenticated).toBe(true);
    expect(typeof body.expires_at).toBe("string");
    // Never leaks the secret or upstream token.
    expect(JSON.stringify(body)).not.toContain(SECRET);
    expect(JSON.stringify(body)).not.toContain(API_TOKEN);
  });

  it("reports unauthenticated for an expired cookie", async () => {
    const value = signSession(SECRET, 60, Date.now() - 120_000);
    const res = await sessionGet(
      new Request("http://localhost:3000/api/auth/session", {
        headers: { cookie: cookieHeader(value) },
      }),
    );
    expect(await res.json()).toEqual({ authenticated: false });
  });

  it("reports unauthenticated for a forged cookie", async () => {
    const res = await sessionGet(
      new Request("http://localhost:3000/api/auth/session", {
        headers: { cookie: cookieHeader("v1.9999999999.ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff") },
      }),
    );
    expect(await res.json()).toEqual({ authenticated: false });
  });
});

// ── Logout ────────────────────────────────────────────────────────────────

describe("POST /api/auth/logout", () => {
  it("clears the session cookie (Max-Age=0) and succeeds idempotently", async () => {
    const res = await logoutPost(
      new Request("http://localhost:3000/api/auth/logout", {
        method: "POST",
        headers: { origin: "http://localhost:3000" },
      }),
    );
    expect(res.status).toBe(200);
    const setCookie = res.headers.get("set-cookie");
    expect(setCookie).toContain(`${SESSION_COOKIE_NAME}=;`);
    expect(setCookie).toContain("Max-Age=0");
    expect(setCookie).toContain("HttpOnly");
  });

  it("requires an allowed Origin (CSRF)", async () => {
    const cookie = cookieHeader(signSession(SECRET, 3600));
    const res = await logoutPost(
      new Request("http://localhost:3000/api/auth/logout", {
        method: "POST",
        headers: { origin: "https://evil.example", cookie },
      }),
    );
    expect(res.status).toBe(403);
    const session = await sessionGet(
      new Request("http://localhost:3000/api/auth/session", { headers: { cookie } }),
    );
    expect((await session.json()).authenticated).toBe(true);
  });

  it("rejects a logged-out cookie at both boundaries and preserves a separate session", async () => {
    const now = Date.now();
    const cookie = cookieHeader(signSession(SECRET, 3600, now));
    const other = cookieHeader(signSession(SECRET, 3600, now));
    const res = await logoutPost(new Request("http://localhost:3000/api/auth/logout", {
      method: "POST",
      headers: { origin: "http://localhost:3000", cookie },
    }));
    expect(res.status).toBe(200);

    const status = (value: string) => sessionGet(new Request("http://localhost:3000/api/auth/session", {
      headers: { cookie: value },
    }));
    expect(await (await status(cookie)).json()).toEqual({ authenticated: false });
    expect((await (await status(other)).json()).authenticated).toBe(true);

    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const proxied = await bffGet(new Request("http://localhost:3000/api/bff/profiles", {
      headers: { cookie },
    }), ctx(["profiles"]));
    expect(proxied.status).toBe(401);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

// ── Proxy: authentication and authorization ───────────────────────────────

describe("BFF proxy — session gate", () => {
  it("returns 401 without a session cookie and never calls upstream", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const res = await bffGet(
      new Request("http://localhost:3000/api/bff/profiles"),
      ctx(["profiles"]),
    );
    expect(res.status).toBe(401);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("returns 401 for an expired session", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const expired = signSession(SECRET, 60, Date.now() - 120_000);
    const res = await bffGet(
      new Request("http://localhost:3000/api/bff/profiles", {
        headers: { cookie: cookieHeader(expired) },
      }),
      ctx(["profiles"]),
    );
    expect(res.status).toBe(401);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

// ── Proxy: allowlist ──────────────────────────────────────────────────────

describe("BFF proxy — allowlist", () => {
  const validCookie = () => cookieHeader(signSession(SECRET, 3600));

  it("proxies an allowlisted GET and attaches the server-side bearer token", async () => {
    const fetchMock = vi.fn(async () =>
      new Response(JSON.stringify([{ id: 1 }]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const res = await bffGet(
      new Request("http://localhost:3000/api/bff/profiles", {
        headers: { cookie: validCookie(), authorization: "Bearer client-spoofed-token" },
      }),
      ctx(["profiles"]),
    );
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual([{ id: 1 }]);

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [URL, RequestInit];
    expect(String(url)).toBe("http://api.internal.test:8000/profiles");
    const headers = init.headers as Record<string, string>;
    // The server token is attached; the client's spoofed token is NOT forwarded.
    expect(headers["Authorization"]).toBe(`Bearer ${API_TOKEN}`);
    expect(JSON.stringify(headers)).not.toContain("client-spoofed-token");
    // The client's session cookie is NOT forwarded upstream.
    expect(JSON.stringify(headers)).not.toContain(SESSION_COOKIE_NAME);
  });

  it("rejects unknown paths with 404 without calling upstream", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    for (const path of [["admin"], ["profiles", "1", "secret"], ["docs"], ["health"]]) {
      const res = await bffGet(
        new Request(`http://localhost:3000/api/bff/${path.join("/")}`, {
          headers: { cookie: validCookie() },
        }),
        ctx(path),
      );
      expect(res.status).toBe(404);
    }
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("rejects disallowed methods with 405 without calling upstream", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    // PATCH /profiles is allowlisted; PATCH /outreach/drafts is not.
    const res = await bffPatch(
      new Request("http://localhost:3000/api/bff/outreach/drafts", {
        method: "PATCH",
        headers: { cookie: validCookie(), origin: "http://localhost:3000" },
        body: "{}",
      }),
      ctx(["outreach", "drafts"]),
    );
    expect(res.status).toBe(405);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("blocks path traversal attempts with 400 without calling upstream", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const attempts = [
      ["..", "..", "etc", "passwd"],
      ["profiles", ".."],
      ["."],
      ["%2e%2e"],
      ["profiles%2f..%2fadmin"],
      ["profiles;drop"],
      ["profiles?"],
      ["profiles#"],
    ];
    for (const path of attempts) {
      const res = await bffGet(
        new Request("http://localhost:3000/api/bff/x", {
          headers: { cookie: validCookie() },
        }),
        ctx(path),
      );
      expect(res.status, `path ${JSON.stringify(path)}`).toBe(400);
    }
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("preserves the query string and allowlisted binary responses", async () => {
    const fetchMock = vi.fn(async () =>
      new Response(new Uint8Array([1, 2, 3]), {
        status: 200,
        headers: {
          "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
          "Content-Disposition": "attachment; filename=opportunities.xlsx",
        },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const res = await bffGet(
      new Request(
        "http://localhost:3000/api/bff/exports/opportunities.xlsx?planning_horizon=NOW&min_match_score=70",
        { headers: { cookie: validCookie() } },
      ),
      ctx(["exports", "opportunities.xlsx"]),
    );
    expect(res.status).toBe(200);
    expect(res.headers.get("content-type")).toContain("spreadsheetml");
    expect(res.headers.get("content-disposition")).toContain("opportunities.xlsx");
    const [url] = fetchMock.mock.calls[0] as unknown as [URL];
    expect(String(url)).toBe(
      "http://api.internal.test:8000/exports/opportunities.xlsx?planning_horizon=NOW&min_match_score=70",
    );
  });

  it("fails closed (503) when API_AUTH_TOKEN is not configured", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    delete process.env.API_AUTH_TOKEN;
    const res = await bffGet(
      new Request("http://localhost:3000/api/bff/profiles", {
        headers: { cookie: validCookie() },
      }),
      ctx(["profiles"]),
    );
    expect(res.status).toBe(503);
    const body = await res.json();
    expect(body.detail).toContain("API_AUTH_TOKEN");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("returns 502 when the upstream API is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new Error("ECONNREFUSED"); }));
    const res = await bffGet(
      new Request("http://localhost:3000/api/bff/profiles", {
        headers: { cookie: validCookie() },
      }),
      ctx(["profiles"]),
    );
    expect(res.status).toBe(502);
  });
});

// ── Proxy: CSRF on state-changing methods ─────────────────────────────────

describe("BFF proxy — CSRF", () => {
  const validCookie = () => cookieHeader(signSession(SECRET, 3600));

  it("rejects a cross-site POST (wrong Origin) with 403 and no upstream call", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const res = await bffPost(
      new Request("http://localhost:3000/api/bff/profiles", {
        method: "POST",
        headers: {
          cookie: validCookie(),
          origin: "https://evil.example",
          "content-type": "application/json",
        },
        body: JSON.stringify({ name: "x" }),
      }),
      ctx(["profiles"]),
    );
    expect(res.status).toBe(403);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("rejects a state-changing request with no Origin header (403)", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const res = await bffPost(
      new Request("http://localhost:3000/api/bff/profiles", {
        method: "POST",
        headers: { cookie: validCookie(), "content-type": "application/json" },
        body: JSON.stringify({ name: "x" }),
      }),
      ctx(["profiles"]),
    );
    expect(res.status).toBe(403);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("rejects cross-site requests flagged by Sec-Fetch-Site", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const res = await bffPost(
      new Request("http://localhost:3000/api/bff/profiles", {
        method: "POST",
        headers: {
          cookie: validCookie(),
          origin: "http://localhost:3000",
          "sec-fetch-site": "cross-site",
          "content-type": "application/json",
        },
        body: JSON.stringify({ name: "x" }),
      }),
      ctx(["profiles"]),
    );
    expect(res.status).toBe(403);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("allows a same-origin POST from the allowed Origin and forwards the body", async () => {
    const fetchMock = vi.fn(async () =>
      new Response(JSON.stringify({ id: 1 }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const res = await bffPost(
      new Request("http://localhost:3000/api/bff/profiles", {
        method: "POST",
        headers: {
          cookie: validCookie(),
          origin: "http://localhost:3000",
          "content-type": "application/json",
        },
        body: JSON.stringify({ name: "Alice" }),
      }),
      ctx(["profiles"]),
    );
    expect(res.status).toBe(200);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [URL, RequestInit];
    expect(String(url)).toBe("http://api.internal.test:8000/profiles");
    expect(init.method).toBe("POST");
    expect(new TextDecoder().decode(init.body as ArrayBuffer)).toBe('{"name":"Alice"}');
    const headers = init.headers as Record<string, string>;
    expect(headers["Authorization"]).toBe(`Bearer ${API_TOKEN}`);
  });

  it("does not require Origin on GET (safe method)", async () => {
    const fetchMock = vi.fn(async () =>
      new Response("[]", { status: 200, headers: { "Content-Type": "application/json" } }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const res = await bffGet(
      new Request("http://localhost:3000/api/bff/actions", {
        headers: { cookie: validCookie() },
      }),
      ctx(["actions"]),
    );
    expect(res.status).toBe(200);
  });
});
