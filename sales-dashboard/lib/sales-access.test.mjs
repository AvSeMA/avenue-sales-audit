import { test } from "node:test";
import assert from "node:assert/strict";
import { salesScope, scopeDashboard } from "./sales-access.mjs";
const manager = { app_metadata: { sales_access: { enabled: true, role: "manager", manager_id: "A" } } };
test("missing and user-editable permissions are denied", () => {
  assert.equal(salesScope(null), null);
  assert.equal(salesScope({ user_metadata: manager.app_metadata }), null);
  assert.equal(salesScope({ app_metadata: {} }), null);
});
test("manager scope is mandatory and cannot be overridden", () => {
  assert.deepEqual(salesScope(manager), { managerId: "A", admin: false });
  assert.equal(salesScope(manager, "B"), null);
  assert.equal(salesScope(manager, "A").managerId, "A");
});
test("disabled access is denied", () => {
  assert.equal(salesScope({ app_metadata: { sales_access: { ...manager.app_metadata.sales_access, enabled: false } } }), null);
});
test("explicit administrator may select a manager", () => {
  assert.deepEqual(salesScope({ app_metadata: { sales_access: { enabled: true, role: "admin" } } }, "B"), { managerId: "B", admin: true });
});
test("global dictionaries and counts are not exposed to managers", () => {
  const data = scopeDashboard({ source_event_count: 100, filter_options: { managers: [{ id: "A" }, { id: "B" }], sources: [{ id: "secret" }] } }, salesScope(manager));
  assert.equal(data.source_event_count, null);
  assert.deepEqual(data.filter_options.managers, [{ id: "A" }]);
  assert.deepEqual(data.filter_options.sources, []);
});
