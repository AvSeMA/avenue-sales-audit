import { test, expect } from "@playwright/test";
import { createServer } from "node:http";
import type { IncomingMessage, ServerResponse } from "node:http";
import { createHmac } from "node:crypto";

// Only synthetic users and tokens. This test never connects to the hosted project.
test("real Next HTTP login and analytics authorization against loopback Auth/RPC", async ({ playwright }) => {
  expect(process.env.SUPABASE_URL).toBe("http://127.0.0.1:54321");
  expect(process.env.SUPABASE_ANON_KEY).toBe("synthetic-anon-only");
  // The app must use end-user JWTs even when a server-key canary exists.
  const manager = { enabled: true, role: "manager", manager_id: "A" };
  const roles = [
    { name: "admin", app: { enabled: true, role: "admin" }, user: {} },
    { name: "manager", app: manager, user: {} },
    { name: "disabled", app: { ...manager, enabled: false }, user: {} },
    { name: "forged", app: null, user: { sales_access: manager } },
  ];
  const sessions = new Map<string, Record<string, unknown>>();
  const calls: Array<{ endpoint: string; filters: Record<string, string> }> = [];
  function json(res: ServerResponse, status: number, body: unknown) {
    res.writeHead(status, { "content-type": "application/json" });
    res.end(JSON.stringify(body));
  }
  async function body(req: IncomingMessage) {
    const chunks: Buffer[] = [];
    for await (const chunk of req) chunks.push(Buffer.from(chunk));
    return JSON.parse(Buffer.concat(chunks).toString() || "{}");
  }
  const server = createServer(async (req, res) => {
    try {
      const url = new URL(req.url || "/", "http://127.0.0.1:54321");
      const bearer = String(req.headers.authorization || "").replace(/^Bearer /, "");
      if (url.pathname === "/auth/v1/token" && req.method === "POST") {
        const input = await body(req);
        const index = roles.findIndex(r => input.email === r.name + "@example.test");
        if (index < 0 || input.password !== "fixture-password")
          return json(res, 400, { error: "invalid_grant", error_description: "Invalid login credentials", error_code: "invalid_credentials" });
        const r = roles[index];
        const id = "00000000-0000-4000-8000-00000000000" + (index + 1);
        const now = Math.floor(Date.now() / 1000);
        const user = { id, email: input.email, aud: "authenticated", role: "authenticated",
          app_metadata: { provider: "email", providers: ["email"], ...(r.app ? { sales_access: r.app } : {}) },
          user_metadata: r.user, created_at: new Date().toISOString(), identities: [] };
        const header = Buffer.from(JSON.stringify({ alg: "HS256", typ: "JWT" })).toString("base64url");
        const payload = Buffer.from(JSON.stringify({ sub: id, aud: "authenticated", role: "authenticated", exp: now + 3600, iat: now })).toString("base64url");
        const unsigned = header + "." + payload;
        const token = unsigned + "." + createHmac("sha256", "synthetic-fixture-only").update(unsigned).digest("base64url");
        sessions.set(token, user);
        return json(res, 200, { access_token: token, refresh_token: "fixture-refresh-" + index, expires_in: 3600, expires_at: now + 3600, token_type: "bearer", user });
      }
      if (url.pathname === "/auth/v1/user") {
        const user = sessions.get(bearer);
        return user ? json(res, 200, user) : json(res, 401, { message: "Invalid session" });
      }
      if (url.pathname.startsWith("/rest/v1/rpc/")) {
        const session = sessions.get(bearer);
        if (!session || req.headers["content-profile"] !== "public")
          return json(res, 403, { code: "42501", message: "Expected end-user token and public schema" });
        const identity = String(session.email).split("@")[0];
        // Model the database-owned entitlement mapping, independent of user_metadata.
        if (identity !== "admin" && identity !== "manager")
          return json(res, 403, { code: "42501", message: "sales access denied" });
        const input = await body(req);
        const filters = { ...(input.p_filters || {}) };
        if (identity === "manager") {
          if (filters.manager_id && filters.manager_id !== "A")
            return json(res, 403, { code: "42501", message: "manager scope denied" });
          filters.manager_id = "A";
        }
        calls.push({ endpoint: url.pathname, filters });
        const rows = [{ manager_id: "A", deal_id: "A-1" }, { manager_id: "B", deal_id: "B-1" }]
          .filter(row => !filters.manager_id || row.manager_id === filters.manager_id);
        if (url.pathname.endsWith("/get_sales_deals_scoped_v1"))
          return json(res, 200, { rows: rows.map(row => ({ ...row, total_count: rows.length })), total_count: rows.length, available: true, status: "ready", published_version: filters.published_version });
        if (url.pathname.endsWith("/get_sales_dashboard_scoped_v1"))
          return json(res, 200, { status: "ready", published_version: 2, metrics: { deals_count: rows.length },
            source_event_count: identity === "manager" ? null : 2, managers: rows,
            filter_options: { managers: (identity === "manager" ? ["A"] : ["A", "B"]).map(id => ({ id })), sources: identity === "manager" ? [] : [{ id: "global" }] } });
      }
      return json(res, 404, { message: "Unknown fixture endpoint" });
    } catch { return json(res, 500, { message: "Fixture error" }); }
  });
  await new Promise<void>((resolve, reject) => {
    server.once("error", reject);
    server.listen(54321, "127.0.0.1", resolve);
  });
  const baseURL = "http://127.0.0.1:3100";
  const contexts: Awaited<ReturnType<typeof playwright.request.newContext>>[] = [];
  async function login(name: string) {
    const ctx = await playwright.request.newContext({ baseURL });
    contexts.push(ctx);
    const response = await ctx.post("/api/auth/login", { data: { email: name + "@example.test", password: "fixture-password" } });
    expect(response.status(), "login " + name).toBe(200);
    expect(response.headers()["cache-control"]).toContain("no-store");
    return ctx;
  }
  const query = "?date_from=2026-11-01&date_to=2026-11-02";
  const detailQuery = query + "&published_version=2";
  try {
    const admin = await login("admin");
    let response = await admin.get("/api/dashboard" + query);
    expect(response.status()).toBe(200);
    expect(response.headers()["cache-control"]).toContain("no-store");
    expect((await response.json()).metrics.deals_count).toBe(2);

    const managerContext = await login("manager");
    response = await managerContext.get("/api/dashboard" + query);
    expect(response.status()).toBe(200);
    const dashboard = await response.json();
    expect(dashboard.metrics.deals_count).toBe(1);
    expect(dashboard.source_event_count).toBeNull();
    expect(dashboard.filter_options.managers).toEqual([{ id: "A" }]);
    expect(dashboard.filter_options.sources).toEqual([]);
    expect(calls.at(-1)?.filters.manager_id).toBe("A");
    response = await managerContext.get("/api/details" + detailQuery);
    expect(response.status()).toBe(200);
    expect((await response.json()).rows.map((r: { manager_id: string }) => r.manager_id)).toEqual(["A"]);

    expect(calls.at(-1)?.filters.published_version).toBe("2");
    expect((await managerContext.get("/api/details" + query)).status()).toBe(400);
    const allowedCalls = calls.length;
    expect((await managerContext.get("/api/dashboard" + query + "&manager_id=B")).status()).toBe(403);
    expect((await managerContext.get("/api/details" + detailQuery + "&manager_id=B")).status()).toBe(403);
    expect((await managerContext.get("/api/dashboard" + query + "&manager_id=A&manager_id=B")).status()).toBe(400);
    expect((await managerContext.get("/api/details" + detailQuery + "&limit=-1")).status()).toBe(400);
    expect((await managerContext.get("/api/dashboard?date_from=2026-11-31&date_to=2026-12-01")).status()).toBe(400);
    for (const name of ["disabled", "forged"]) {
      const denied = await login(name);
      expect((await denied.get("/api/dashboard" + query)).status()).toBe(403);
      expect((await denied.get("/api/details" + detailQuery)).status()).toBe(403);
    }
    expect(calls.length).toBe(allowedCalls);
  } finally {
    await Promise.all(contexts.map(ctx => ctx.dispose()));
    server.closeAllConnections();
    await new Promise<void>(resolve => server.close(() => resolve()));
  }
});
