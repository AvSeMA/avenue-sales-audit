import { test, expect } from "@playwright/test";

test("anonymous analytics requests are rejected", async ({ request }) => {
  for (const route of [
    "/api/dashboard",
    "/api/dashboard?manager_id=synthetic-manager",
    "/api/details?date_from=2026-11-01&date_to=2026-11-02&manager_id=synthetic-manager",
  ]) {
    const response = await request.get(route);
    expect(response.status()).toBe(401);
    expect(await response.json()).toEqual({ error: "unauthorized" });
  }
});

test("malformed login requests are rejected without contacting Auth", async ({ request }) => {
  const response = await request.post("/api/auth/login", { data: { email: 123, password: "" } });
  expect(response.status()).toBe(400);
  expect(await response.json()).toEqual({ error: "Invalid credentials" });
});
