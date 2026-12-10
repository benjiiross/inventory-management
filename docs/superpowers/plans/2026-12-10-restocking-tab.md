# Restocking Tab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a budget-driven Restocking tab that recommends items from the demand forecast, submits an order to an in-memory backend, and shows submitted orders with delivery lead time in the Orders tab.

**Architecture:** Cost and lead time are added to `demand_forecasts.json`. FastAPI gets `POST` and `GET /api/restocking-orders` backed by a module-level list. The frontend computes the greedy recommendation from `/api/demand`, posts SKUs and quantities only, and Orders renders the list.

**Tech Stack:** FastAPI, Pydantic 2, pytest + TestClient, Vue 3 Composition API (Options-style `setup()` as in existing views), Vue Router, Axios.

**Spec:** `docs/superpowers/specs/2026-12-10-restocking-tab-design.md`

## Global Constraints

- No commits or pushes unless the user asks. The repo is public: no credentials, hostnames or registry URLs.
- Any `.vue` file creation or significant change goes through the `vue-expert` subagent (project CLAUDE.md).
- Backend tests follow the `backend-api-test` skill (pytest classes, `client` fixture from `tests/backend/conftest.py`).
- Vue: unique `v-for` keys (SKU or id), loading/error states, validate dates before parsing, no emojis, slate palette (`#0f172a`, `#64748b`, `#e2e8f0`), status colors green/blue/yellow/red.
- Every user-visible string goes in both `client/src/locales/en.js` and `ja.js`. Money is shown with `formatCurrency(amount, currentCurrency.value)` from `client/src/utils/currency.js` (USD amounts, JPY conversion is built in).
- Order storage is in memory only. The server computes price, total, lead time and delivery date. The client sends only `sku` and `quantity`.
- Order numbers are `RST-0001`, `RST-0002`, ...; status is `Submitted`.
- Illustrative demo values (flag to user at the end): see Task 1.

## Review Focus

- Empty item list on POST: expect 422, nothing stored.
- Quantity 0 or negative: expect 422.
- Unknown SKU: expect 404, nothing stored.
- Same SKU twice in one request: expect 422 (my call, avoids ambiguous totals).
- Client-supplied `unit_cost` or `total_value` in the payload: ignored, server values win.
- Budget at 0 or below the cheapest line: no recommendations, "Place Order" disabled, no crash.
- Orders tab with zero submitted orders: empty state, existing table unaffected.
- Language set to Japanese: new strings translated, amounts in yen.

---

## File Structure

- Modify `server/data/demand_forecasts.json`: add `unit_cost`, `lead_time_days`.
- Modify `server/main.py`: `DemandForecast` fields, 3 new models, 2 endpoints, `restocking_orders` import.
- Modify `server/mock_data.py`: `restocking_orders = []`.
- Create `tests/backend/test_restocking.py`.
- Modify `client/src/api.js`: 2 methods.
- Modify `client/src/main.js`, `client/src/App.vue`: route, nav link, hide filter bar on `/restocking` only if the bar is shown globally (check first).
- Modify `client/src/locales/en.js`, `ja.js`: `nav.restocking`, `restocking.*`, `orders.submitted.*`.
- Create `client/src/views/Restocking.vue`.
- Modify `client/src/views/Orders.vue`: Submitted Orders section.
- Modify `CLAUDE.md` API endpoint list (one line).

## Task 1: Backend data, models, endpoints (TDD)

**Files:**
- Modify: `server/data/demand_forecasts.json`, `server/main.py`, `server/mock_data.py`
- Create: `tests/backend/test_restocking.py`

**Interfaces:**
- Produces: `GET /api/demand` items now include `unit_cost: float`, `lead_time_days: int`.
- Produces: `POST /api/restocking-orders` body `{"items": [{"sku": str, "quantity": int}]}` returns 201 with `RestockingOrder`: `id: str`, `order_number: str`, `items: List[{sku, name, quantity, unit_cost}]`, `total_value: float`, `lead_time_days: int`, `order_date: str` (ISO), `expected_delivery: str` (ISO), `status: str`.
- Produces: `GET /api/restocking-orders` returns `List[RestockingOrder]`, newest first.
- Produces: `mock_data.restocking_orders: list` (module-level, mutated in place).

- [ ] **Step 1: Write failing tests in `tests/backend/test_restocking.py`.** An autouse fixture calls `restocking_orders.clear()` (import from `mock_data`) before and after each test. Test names and assertions:
  - `test_demand_has_cost_and_lead_time`: every `/api/demand` item has `unit_cost > 0` and `lead_time_days >= 1`; PSU-501 `unit_cost == 18.99`.
  - `test_create_order_computes_totals_server_side`: POST `[{"sku":"PSU-501","quantity":10},{"sku":"WDG-001","quantity":2}]` plus extra payload keys `unit_cost: 1` and `total_value: 1` on the first item and top level: 201, `order_number == "RST-0001"`, `status == "Submitted"`, `total_value == round(10*18.99 + 2*42.5, 2)`, `lead_time_days == 14`, items carry server `unit_cost`.
  - `test_expected_delivery_is_order_date_plus_lead_time`: parse both ISO strings, difference in days equals `lead_time_days`.
  - `test_list_is_newest_first`: two POSTs, GET returns `RST-0002` then `RST-0001`.
  - `test_empty_items_rejected` (422, GET returns `[]`), `test_non_positive_quantity_rejected` (0 and -5, 422), `test_unknown_sku_returns_404` (nothing stored), `test_duplicate_sku_rejected` (422).
  - `test_list_empty_by_default`: GET returns `[]`.

- [ ] **Step 2: Run and confirm failures.** Run: `cd server && uv run pytest ../tests/backend/test_restocking.py -v`. Expected: FAIL (404 on the new routes, missing fields).

- [ ] **Step 3: Add data fields.** In `demand_forecasts.json` set per SKU `(unit_cost, lead_time_days)`: WDG-001 (42.50, 14), BRG-102 (18.75, 10), GSK-203 (6.40, 7), MTR-304 (310.00, 21), FLT-405 (12.30, 7), VLV-506 (54.00, 12), PSU-501 (18.99, 9), SNR-420 (9.80, 8), CTL-330 (76.50, 15). Only PSU-501 is a real inventory cost; the rest are demo values.

- [ ] **Step 4: Implement in `server/main.py`.** Add `unit_cost: float` and `lead_time_days: int` to `DemandForecast`. Add models `RestockingLineRequest(sku: str, quantity: int = Field(ge=1))`, `CreateRestockingOrderRequest(items: List[RestockingLineRequest] = Field(min_length=1))`, `RestockingOrder` (fields above). Add `restocking_orders = []` to `mock_data.py` and import it. `POST /api/restocking-orders` (`status_code=201`, `response_model=RestockingOrder`): reject duplicate SKUs with `HTTPException(422)`, look each SKU up in `demand_forecasts` (404 if missing), build items with server `unit_cost` and item name, `total_value = round(sum(...), 2)`, `lead_time_days = max(...)`, `order_date = datetime.now().isoformat(timespec="seconds")`, `expected_delivery = order_date + timedelta(days=lead_time_days)`, `order_number = f"RST-{len(restocking_orders)+1:04d}"`, `id = str(len(restocking_orders)+1)`, append and return. `GET` returns `list(reversed(restocking_orders))`.

- [ ] **Step 5: Run full backend suite.** Run: `cd server && uv run pytest ../tests -v`. Expected: all pass, including pre-existing tests.

## Task 2: Frontend plumbing (api, route, nav, i18n)

**Files:**
- Modify: `client/src/api.js`, `client/src/main.js`, `client/src/App.vue`, `client/src/locales/en.js`, `client/src/locales/ja.js`

**Interfaces:**
- Produces: `api.createRestockingOrder(items: {sku: string, quantity: number}[]) -> Promise<RestockingOrder>`; `api.getRestockingOrders() -> Promise<RestockingOrder[]>`.
- Produces: route `/restocking` rendering `Restocking` (imported from `@/views/Restocking.vue` style path used in `main.js`: `./views/Restocking.vue`).
- Produces: i18n keys `nav.restocking`; `restocking.{title, description, budget, allocated, remaining, recommended, noRecommendations, placeOrder, placing, orderPlaced, viewOrders, orderFailed, totalCost, leadTime, days, table.{select, sku, item, trend, quantity, unitCost, lineCost, leadTime}}`; `orders.submitted.{title, empty, orderNumber, submitted, items, total, leadTime, expectedDelivery, status, days}`.

- [ ] **Step 1: Add the two `api.js` methods** following the existing `axios` style (`POST` to `/restocking-orders`, `GET` from it).
- [ ] **Step 2: Add route and nav link.** In `main.js` import `Restocking` and add `{ path: '/restocking', component: Restocking }`. In `App.vue` add a `router-link` to `/restocking` with `t('nav.restocking')`, after Demand Forecast. Check whether `FilterBar` is rendered for all routes; if so, hide it on `/restocking` because the page has no filterable fields.
- [ ] **Step 3: Add English and Japanese strings** for every key listed under Produces, same nesting in both files. Japanese must be real translations, not English copies.
- [ ] **Step 4: Verify.** Run: `cd client && npm run build`. Expected: build succeeds (the `Restocking.vue` import resolves after Task 3, so do this step after Task 3 or create the file first).

## Task 3: Restocking view (vue-expert)

**Files:**
- Create: `client/src/views/Restocking.vue`

**Interfaces:**
- Consumes: `api.getDemandForecasts()`, `api.createRestockingOrder(items)`, i18n keys from Task 2, `formatCurrency`.

Implement via the `vue-expert` subagent with this contract:
- Loads forecasts on mount with loading and error states.
- `maxBudget` computed: sum of `forecasted_demand * unit_cost` for all forecasts, rounded up to the next 1000. Slider `min=0`, `max=maxBudget`, `step=500`, default budget 25% of max (rounded to step). Show the current budget, allocated total and remaining amount.
- `recommendations` computed: sort forecasts by trend rank (`increasing`, `stable`, `decreasing`), then by `(forecasted_demand - current_demand) / current_demand` descending. Walk the list: if `forecasted_demand * unit_cost <= remaining`, include the line at quantity `forecasted_demand` and subtract; otherwise skip and continue.
- Each recommended line has a checkbox, checked by default, reset to all-checked whenever the budget changes. Table shows SKU, item, trend, quantity, unit cost, line cost, lead time. Footer shows selected total and order lead time (max of selected lines).
- "Place Order" disabled when nothing is selected or while submitting. On success show a confirmation with the order number and a `router-link` to `/orders`; on failure show `restocking.orderFailed`. Never send prices.
- Empty state (`restocking.noRecommendations`) when budget is below the cheapest line.

- [ ] **Step 1: Delegate to `vue-expert`** with this section, Global Constraints and the i18n keys.
- [ ] **Step 2: Verify build.** Run: `cd client && npm run build`. Expected: success.
- [ ] **Step 3: Manual check at `http://localhost:3000/restocking`:** slider at 0 shows the empty state and a disabled button; slider at max shows all 9 items; unticking a line lowers the total and can change the order lead time.

## Task 4: Submitted Orders section in Orders

**Files:**
- Modify: `client/src/views/Orders.vue`

**Interfaces:**
- Consumes: `api.getRestockingOrders()`, keys `orders.submitted.*`, `formatCurrency`.

Delegate to `vue-expert`: add a "Submitted Orders" card above the existing "All Orders" card. Fetch on mount, independent of the filter watchers and of the main loading state (a failure here must not hide the main table). Columns: order number, submitted date (use existing `formatDate`), items (name x quantity per line), total, lead time in days, expected delivery date, status. Empty state `orders.submitted.empty`. Use SKU/id keys.

- [ ] **Step 1: Delegate and apply.**
- [ ] **Step 2: Verify build.** Run: `cd client && npm run build`. Expected: success.
- [ ] **Step 3: Manual check:** place an order on `/restocking`, open `/orders`, see the new row with the right lead time. Restart the backend and confirm the section returns to its empty state.

## Task 5: End-to-end check and docs

**Files:**
- Modify: `CLAUDE.md` (API Endpoints list: add `POST/GET /api/restocking-orders`).

- [ ] **Step 1: Full backend run.** `cd server && uv run pytest ../tests -v`. Expected: all pass.
- [ ] **Step 2: Live API smoke test.** `curl -s -X POST localhost:8001/api/restocking-orders -H 'content-type: application/json' -d '{"items":[{"sku":"PSU-501","quantity":10}]}'` returns 201 with `RST-0001`; `curl -s localhost:8001/api/restocking-orders` lists it. (Restart the backend afterwards to clear the test order.)
- [ ] **Step 3: Switch language to Japanese** and confirm the Restocking page, nav link and Submitted Orders section show Japanese text and yen amounts.
- [ ] **Step 4: Update `CLAUDE.md`** with the one-line endpoint entry.
