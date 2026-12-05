import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { formatINR, formatDate, cn } = require("./lib/utils.cjs");

test("formatINR formats Indian Rupee Lakhs/Crores and negative values accurately", () => {
  assert.equal(formatINR(0), "₹0.00");
  assert.equal(formatINR(123456.78), "₹1,23,456.78");
  assert.equal(formatINR(-5000), "-₹5,000.00");
  assert.equal(formatINR(null), "₹0.00");
  assert.equal(formatINR(undefined), "₹0.00");
});

test("formatDate handles valid ISO dates and rejects invalid strings gracefully", () => {
  const formatted = formatDate("2026-12-05T10:30:00Z");
  assert.ok(formatted.includes("2026"));
  assert.equal(formatDate("not-a-date"), "not-a-date");
});

test("cn merges Tailwind classes cleanly without duplicates", () => {
  assert.equal(cn("px-2 py-1", "px-4"), "py-1 px-4");
});
