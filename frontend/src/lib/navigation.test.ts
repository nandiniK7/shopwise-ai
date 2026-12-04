import { describe, expect, it } from "vitest";

import { DEFAULT_AFTER_LOGIN, loginPathFor, safeNextPath } from "./navigation";

describe("safeNextPath", () => {
  it.each(["/dashboard", "/lists/123?tab=items", "/products#top"])("allows %s", (path) => {
    expect(safeNextPath(path)).toBe(path);
  });

  it.each([
    null,
    "",
    "https://evil.example",
    "//evil.example",
    "/\\evil.example",
    "javascript:alert(1)",
    "dashboard",
    "/login",
    "/register?next=/x",
    "/ok\nSet-Cookie:x",
  ])("rejects %s", (path) => {
    expect(safeNextPath(path)).toBe(DEFAULT_AFTER_LOGIN);
  });
});

describe("loginPathFor", () => {
  it("encodes the return path", () => {
    expect(loginPathFor("/lists/1?x=a&y=b")).toBe("/login?next=%2Flists%2F1%3Fx%3Da%26y%3Db");
  });
});
