// Unit tests for the BFF session layer: HMAC signing, verification,
// expiry, tampering resistance, and cookie attribute serialization.

import { describe, it, expect } from "vitest";
import {
  signSession,
  verifySession,
  sessionCookieHeader,
  clearSessionCookieHeader,
  SESSION_COOKIE_NAME,
} from "@/lib/server/session";

const SECRET = "test-session-secret-0123456789abcdef";
const OTHER_SECRET = "a-completely-different-secret-9876543210zyxwvu";

describe("session signing and verification", () => {
  it("round-trips a valid session", () => {
    const value = signSession(SECRET, 3600);
    const result = verifySession(SECRET, value);
    expect(result.ok).toBe(true);
    if (result.ok) {
      const skew = Math.abs(result.expiresAt - Math.floor(Date.now() / 1000) - 3600);
      expect(skew).toBeLessThanOrEqual(2);
    }
  });

  it("rejects a missing cookie", () => {
    expect(verifySession(SECRET, undefined)).toEqual({
      ok: false,
      reason: "malformed",
    });
    expect(verifySession(SECRET, "")).toEqual({ ok: false, reason: "malformed" });
    expect(verifySession(SECRET, null)).toEqual({ ok: false, reason: "malformed" });
  });

  it("rejects malformed values", () => {
    for (const bad of ["garbage", "v1.abc", "v1.9999999999999", "a.b.c.d", "v1.123.short"]) {
      const result = verifySession(SECRET, bad);
      expect(result.ok).toBe(false);
    }
  });

  it("rejects a tampered expiry (extended session)", () => {
    const value = signSession(SECRET, 60);
    const [version, , id, sig] = value.split(".");
    const forged = `${version}.${Math.floor(Date.now() / 1000) + 999999}.${id}.${sig}`;
    expect(verifySession(SECRET, forged)).toEqual({
      ok: false,
      reason: "bad-signature",
    });
  });

  it("rejects a tampered signature", () => {
    const value = signSession(SECRET, 60);
    const [version, exp, id] = value.split(".");
    const forged = `${version}.${exp}.${id}.AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA`;
    expect(verifySession(SECRET, forged)).toEqual({ ok: false, reason: "bad-signature" });
  });

  it("rejects a session signed with a different secret", () => {
    const value = signSession(OTHER_SECRET, 3600);
    expect(verifySession(SECRET, value)).toEqual({
      ok: false,
      reason: "bad-signature",
    });
  });

  it("rejects an expired session", () => {
    const value = signSession(SECRET, 60, Date.now() - 120_000);
    expect(verifySession(SECRET, value)).toEqual({ ok: false, reason: "expired" });
  });

  it("rejects a session with a bad version prefix", () => {
    const value = signSession(SECRET, 60);
    const forged = value.replace(/^v2\./, "v1.");
    expect(verifySession(SECRET, forged)).toEqual({
      ok: false,
      reason: "bad-version",
    });
  });
});

describe("session cookie attributes", () => {
  it("sets HttpOnly, SameSite=Lax, Path=/ and Max-Age", () => {
    const header = sessionCookieHeader("v1.123.abcdef", 3600, false);
    expect(header).toContain(`${SESSION_COOKIE_NAME}=v1.123.abcdef`);
    expect(header).toContain("HttpOnly");
    expect(header).toContain("SameSite=Lax");
    expect(header).toContain("Path=/");
    expect(header).toContain("Max-Age=3600");
    expect(header).not.toContain("Secure");
  });

  it("adds Secure when secure=true (production)", () => {
    const header = sessionCookieHeader("v1.123.abcdef", 3600, true);
    expect(header).toContain("Secure");
    expect(header).toContain("HttpOnly");
  });

  it("clears the cookie with Max-Age=0 on logout", () => {
    const header = clearSessionCookieHeader(false);
    expect(header).toContain(`${SESSION_COOKIE_NAME}=;`);
    expect(header).toContain("Max-Age=0");
    expect(header).toContain("HttpOnly");
    expect(header).toContain("SameSite=Lax");
  });
});
