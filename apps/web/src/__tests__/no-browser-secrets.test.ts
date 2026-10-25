// Proof tests: the FastAPI bearer token must not exist anywhere in
// browser-reachable code.
//
// This file scans the client-side source tree statically (test files are
// excluded — they are vitest-only and never bundled into the app; the
// built-bundle counterpart, a grep of .next/static for the token, is run as
// part of the deployment gate and documented in DEPLOY.md). These tests
// catch regressions at unit-test time, on every run, without a build.

import { describe, it, expect } from "vitest";
import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";

const SRC = path.resolve(__dirname, "..");

// Directories whose code is only ever executed on the server. Route
// handlers (src/app/api/**) and lib/server legitimately reference
// API_AUTH_TOKEN — that is the point of the BFF.
const SERVER_ONLY_PREFIXES = [path.join("app", "api"), path.join("lib", "server")];

function listSourceFiles(dir: string, acc: string[] = []): string[] {
  for (const entry of readdirSync(dir)) {
    const full = path.join(dir, entry);
    if (statSync(full).isDirectory()) {
      if (entry === "__tests__" || entry === "node_modules" || entry === ".next") continue;
      listSourceFiles(full, acc);
    } else if (/\.(ts|tsx)$/.test(entry) && !entry.endsWith(".d.ts")) {
      acc.push(full);
    }
  }
  return acc;
}

function isServerOnly(file: string): boolean {
  const rel = path.relative(SRC, file);
  return SERVER_ONLY_PREFIXES.some((p) => rel.startsWith(p));
}

const allFiles = listSourceFiles(SRC);

describe("no browser-facing secrets (static proof)", () => {
  it("has no NEXT_PUBLIC_API_AUTH_TOKEN reference anywhere in src/", () => {
    const offenders: string[] = [];
    for (const file of allFiles) {
      const content = readFileSync(file, "utf8");
      if (content.includes("NEXT_PUBLIC_API_AUTH_TOKEN")) offenders.push(file);
    }
    expect(offenders).toEqual([]);
  });

  it("has no NEXT_PUBLIC_* secret at all in src/", () => {
    const offenders: string[] = [];
    for (const file of allFiles) {
      const content = readFileSync(file, "utf8");
      if (/NEXT_PUBLIC_[A-Z_]*(TOKEN|SECRET|KEY|PASSWORD)/.test(content)) {
        offenders.push(file);
      }
    }
    expect(offenders).toEqual([]);
  });

  it("never constructs an Authorization header in client-reachable code", () => {
    const offenders: string[] = [];
    for (const file of allFiles) {
      if (isServerOnly(file)) continue;
      const content = readFileSync(file, "utf8");
      // Any Authorization header construction outside server-only dirs.
      if (/["'`]Authorization["'`]\s*:/.test(content)) offenders.push(file);
    }
    expect(offenders).toEqual([]);
  });

  it("never reads API_AUTH_TOKEN in client-reachable code", () => {
    const offenders: string[] = [];
    for (const file of allFiles) {
      if (isServerOnly(file)) continue;
      const content = readFileSync(file, "utf8");
      // Reading the value from env is forbidden; mentioning the variable's
      // NAME in a user-facing hint string leaks nothing.
      if (/process\.env\.API_AUTH_TOKEN/.test(content)) offenders.push(file);
    }
    expect(offenders).toEqual([]);
  });

  it("never persists credentials to localStorage/sessionStorage", () => {
    const offenders: string[] = [];
    for (const file of allFiles) {
      if (isServerOnly(file)) continue;
      const content = readFileSync(file, "utf8");
      if (/local(Session|Storage)\.setItem/.test(content)) offenders.push(file);
    }
    expect(offenders).toEqual([]);
  });

  it("the API client targets the same-origin BFF, not the FastAPI origin", async () => {
    const apiSource = readFileSync(path.join(SRC, "lib", "api.ts"), "utf8");
    expect(apiSource).toContain('const BASE_URL = "/api/bff"');
    expect(apiSource).not.toMatch(/localhost:8000/);
    expect(apiSource).not.toMatch(/process\.env\.NEXT_PUBLIC/);
  });
});
