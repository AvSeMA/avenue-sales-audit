import test from "node:test";
import assert from "node:assert/strict";
import { changePercent, nullableSum, previousPeriod, ratio } from "./metrics.mjs";

test("ratios preserve the missing-denominator state", () => {
  assert.equal(ratio(2, 0), null);
  assert.equal(ratio(null, 4), null);
  assert.equal(ratio(1, 4), 25);
});

test("percentage change is unavailable when the comparison base is zero", () => {
  assert.equal(changePercent(5, 0), null);
  assert.equal(changePercent(15, 10), 50);
});

test("previous period immediately precedes the selected interval", () => {
  assert.deepEqual(previousPeriod("2026-12-01", "2026-12-10"), {
    dateFrom: "2026-11-21",
    dateTo: "2026-11-30",
  });
});

test("nullable sums do not turn wholly missing values into zero", () => {
  assert.equal(nullableSum([null, undefined]), null);
  assert.equal(nullableSum([null, 0, 4]), 4);
});
