# Bugs fixed

| # | Ticket | Side | Cause in the code | Fix | Test that proves it |
|---|--------|------|-------------------|-----|---------------------|
| 1 | T1 "Every quote says Validation failed" | client (breaks the contract) | `buildQuoteUrl` sent `start=` but the contract name is `start_hour`, so the server never saw a start hour | Renamed the parameter in `static/quote.js` | `tests/quote.test.js` – "buildQuoteUrl uses the contract parameter names"; `test_quote_endpoint_requires_contract_names` |
| 2 | T2 "Total shows ₹NaN" | client | `quoteSummary` read `quote.total_amount`; the API returns `total` | Read `quote.total` | `tests/quote.test.js` – "quoteSummary shows the total…" |
| 3 | T3 "6 PM weekday charged normal price" | server | `is_peak` used `hour > PEAK_FROM`, so 18:00 itself was off-peak | `hour >= PEAK_FROM` | `test_peak_hours_start_at_6_pm` |
| 4 | T4 "Nobody can book 9 PM" | server | `check_slot` used `start_hour + hours >= CLOSE_HOUR`; a booking ending at 22:00 is allowed | `> CLOSE_HOUR` | `test_last_slot_9_pm_is_bookable`, `test_quote_9_pm_via_api` |
| 5 | T5 "GST ₹67, should be ₹68" | server | `int()` cut 67.5 down to 67 | `(subtotal * 18 + 50) // 100` (whole-number half-up rounding) | `test_gst_rounds_half_up` |
| 6 | T6 "Date box shows yesterday after midnight" | client | `toISOString()` gives the UTC date; India is UTC+5:30 | `Intl.DateTimeFormat("en-CA", {timeZone: "Asia/Kolkata"})` | `tests/quote.test.js` – "todayISO uses Indian time" |
