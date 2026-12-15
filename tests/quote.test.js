process.env.TZ = "Asia/Kolkata"; // the arena is in India - set this before any Date is used
const test = require("node:test");
const assert = require("node:assert");
const q = require("../static/quote.js");

test("slotLabel shows 12 PM for noon", () => {
  assert.strictEqual(q.slotLabel(12), "12 PM");
});

test("buildQuoteUrl uses the contract parameter names (T1)", () => {
  assert.strictEqual(
    q.buildQuoteUrl(1, "2026-12-12", 18, 2),
    "/api/quote?court_id=1&date=2026-12-12&start_hour=18&hours=2"
  );
});

test("quoteSummary shows the total from the contract field 'total' (T2)", () => {
  const text = q.quoteSummary({ subtotal: 3200, gst: 576, total: 3776, lines: [{}, {}] });
  assert.strictEqual(text, "2 hours: ₹3,200 + GST ₹576 = ₹3,776");
});

test("todayISO uses Indian time, not UTC (T6)", () => {
  // 20:00 UTC on 12 Dec is 01:30 on 13 Dec in India
  assert.strictEqual(q.todayISO(new Date("2026-12-12T20:00:00Z")), "2026-12-13");
  assert.strictEqual(q.todayISO(new Date("2026-12-12T10:00:00Z")), "2026-12-12");
});
