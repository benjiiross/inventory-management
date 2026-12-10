# Restocking tab: design

## Intent
Let a planner set an available budget and get a recommended restocking order built from the 30-day demand forecast, place it, and then see it in the Orders tab with its delivery lead time.

## Goals
- New "Restocking" tab with a budget slider and a live recommendation list.
- "Place Order" submits the (possibly edited) recommendation.
- Orders tab gets a "Submitted Orders" section showing items, total, lead time and expected delivery.
- English and Japanese strings, USD/JPY formatting, same look as the rest of the app.

## Non-goals
- No database or file persistence. Submitted orders live in backend memory and disappear on restart, like the rest of the app's data.
- No supplier selection, approvals, order editing or cancellation.
- Submitted orders do not feed back into inventory or demand numbers.
- The global filter bar does not apply to the Restocking page (forecast data has no warehouse, category or time fields).

## Anti-goals
- Cost or lead-time numbers invented silently in code. They live in the data file.
- Trusting the browser for prices. The server computes totals from its own data.

## Constraints
- Public repo: no credentials or internal hostnames.
- Stack rules from CLAUDE.md: Vue 3 Composition API, unique `v-for` keys (SKU or id), slate palette, no emojis, `.vue` work goes through the `vue-expert` subagent, backend tests follow the `backend-api-test` skill.
- Only 1 of 9 forecast SKUs (PSU-501) exists in `inventory.json`, so cost and lead time must be added to the forecast data.

## Approaches considered
1. **Add `unit_cost` and `lead_time_days` to `demand_forecasts.json` (chosen).** One source of truth, smallest change. Trade-off: the 8 values for items not in inventory are illustrative demo numbers.
2. New `restocking_catalog.json` keyed by SKU. Leaves demand data untouched but creates a second file to keep in sync.
3. Hard-code defaults in Python. Fastest, but numbers live in code, not data.

Order storage: in-memory POST/GET endpoints (chosen) over a JSON file (writes to a tracked file) or reusing `/api/purchase-orders` (tied to backlog items, does not fit multi-item orders).

## Design

### Data and backend
- `demand_forecasts.json`: add `unit_cost` (PSU-501 uses the real inventory cost, 18.99) and `lead_time_days` to every item. `DemandForecast` model gets both fields.
- New models: `RestockingOrderItem` (sku, name, quantity, unit_cost), `CreateRestockingOrderRequest` (items: sku and quantity only), `RestockingOrder` (id, order_number `RST-0001...`, items, total_value, lead_time_days, order_date, expected_delivery, status `Submitted`).
- `POST /api/restocking-orders`: rejects empty lists, quantity under 1 and unknown SKUs (422 or 404). Looks up cost and lead time server-side, computes the total, sets `lead_time_days` to the longest line, `expected_delivery` to order date plus that many days. Returns 201.
- `GET /api/restocking-orders`: newest first.
- `api.js`: `createRestockingOrder`, `getRestockingOrders`.

### Recommendation (frontend, computed)
- Slider min 0, max = cost of every forecast item at full forecasted quantity, step rounded to a clean amount. Label shows the budget and amount allocated.
- Rank: trend (increasing, then stable, then decreasing), then forecast growth percentage, highest first.
- Greedy fill: add each item at its full `forecasted_demand` quantity if it fits the remaining budget, skip it otherwise and continue down the list.
- Each recommended line has a checkbox (default on) so the user can drop lines. Totals and lead time update live. Lead time for the order is the longest selected line.
- "Place Order" is disabled with nothing selected. On success: confirmation message, order list refreshed, link to Orders.

### Orders tab
- New "Submitted Orders" section above the existing table: order number, submitted date, items, total, lead time in days, expected delivery, status. Empty state when none. Loaded on mount and independent of the filter bar.

### Navigation and i18n
- New `/restocking` route and nav link `t('nav.restocking')`. New `restocking.*` and `orders.submitted*` keys in `en.js` and `ja.js`.

## Left to the builder
- Exact slider step, layout of the recommendation table, and CSS within the existing design system.
- Illustrative cost and lead-time values for the 8 non-inventory SKUs (flagged to the user in the final summary).
- Test layout: new backend tests in `tests/backend/` for both endpoints.
