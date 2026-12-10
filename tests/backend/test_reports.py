"""
Tests for reports API endpoints (quarterly performance and monthly trends).
"""
import pytest


def _expected_monthly(orders):
    """Aggregate raw orders the same way the monthly-trends report should."""
    months = {}
    for order in orders:
        month = order["order_date"][:7]
        bucket = months.setdefault(month, {"order_count": 0, "revenue": 0.0})
        bucket["order_count"] += 1
        bucket["revenue"] += order["total_value"]
    return months


class TestQuarterlyReport:
    """Test suite for /api/reports/quarterly."""

    def test_get_quarterly_report(self, client):
        """Test getting the unfiltered quarterly report."""
        response = client.get("/api/reports/quarterly")
        assert response.status_code == 200

        data = response.json()
        assert [q["quarter"] for q in data] == ["Q1-2025", "Q2-2025", "Q3-2025", "Q4-2025"]
        for quarter in data:
            for field in ["total_orders", "total_revenue", "avg_order_value", "fulfillment_rate"]:
                assert field in quarter, f"Missing field: {field}"

    def test_quarterly_totals_match_orders(self, client):
        """Test that quarterly order counts add up to all orders."""
        all_orders = client.get("/api/orders").json()
        data = client.get("/api/reports/quarterly").json()

        assert sum(q["total_orders"] for q in data) == len(all_orders)

    def test_get_quarterly_report_by_warehouse(self, client):
        """Test that the warehouse filter narrows the quarterly report."""
        tokyo_orders = client.get("/api/orders?warehouse=Tokyo").json()
        data = client.get("/api/reports/quarterly?warehouse=Tokyo").json()

        assert sum(q["total_orders"] for q in data) == len(tokyo_orders)
        assert abs(
            sum(q["total_revenue"] for q in data) - sum(o["total_value"] for o in tokyo_orders)
        ) < 0.01

    def test_get_quarterly_report_by_status(self, client):
        """Test that filtering on Delivered gives a 100% fulfillment rate."""
        data = client.get("/api/reports/quarterly?status=delivered").json()

        assert len(data) > 0
        for quarter in data:
            assert quarter["fulfillment_rate"] == 100.0

    def test_get_quarterly_report_by_month(self, client):
        """Test that a single-month filter keeps only that month's quarter."""
        march_orders = client.get("/api/orders?month=2025-03").json()
        data = client.get("/api/reports/quarterly?month=2025-03").json()

        assert [q["quarter"] for q in data] == ["Q1-2025"]
        assert data[0]["total_orders"] == len(march_orders)

    def test_get_quarterly_report_multiple_filters(self, client):
        """Test that combined filters match the orders endpoint."""
        query = "warehouse=London&category=Sensors&status=Shipped"
        filtered_orders = client.get(f"/api/orders?{query}").json()
        data = client.get(f"/api/reports/quarterly?{query}").json()

        assert sum(q["total_orders"] for q in data) == len(filtered_orders)

    def test_quarterly_revenue_is_rounded(self, client):
        """Test that revenue figures carry at most two decimals."""
        data = client.get("/api/reports/quarterly").json()

        for quarter in data:
            assert round(quarter["total_revenue"], 2) == quarter["total_revenue"]


class TestMonthlyTrendsReport:
    """Test suite for /api/reports/monthly-trends."""

    def test_get_monthly_trends(self, client):
        """Test getting the unfiltered monthly trends."""
        response = client.get("/api/reports/monthly-trends")
        assert response.status_code == 200

        data = response.json()
        assert len(data) == 12
        assert [m["month"] for m in data] == sorted(m["month"] for m in data)

    def test_get_monthly_trends_by_category(self, client):
        """Test that the category filter matches the orders endpoint per month."""
        orders = client.get("/api/orders?category=Actuators").json()
        expected = _expected_monthly(orders)
        data = client.get("/api/reports/monthly-trends?category=actuators").json()

        assert {m["month"] for m in data} == set(expected)
        for month in data:
            assert month["order_count"] == expected[month["month"]]["order_count"]
            assert abs(month["revenue"] - expected[month["month"]]["revenue"]) < 0.01

    def test_get_monthly_trends_by_month(self, client):
        """Test that a single-month filter returns only that month."""
        data = client.get("/api/reports/monthly-trends?month=2025-07").json()

        assert [m["month"] for m in data] == ["2025-07"]

    def test_get_monthly_trends_no_match(self, client):
        """Test that filters matching no orders return an empty list."""
        response = client.get("/api/reports/monthly-trends?warehouse=Nowhere")
        assert response.status_code == 200
        assert response.json() == []

    def test_monthly_revenue_is_rounded(self, client):
        """Test that revenue figures carry at most two decimals."""
        data = client.get("/api/reports/monthly-trends").json()

        for month in data:
            assert round(month["revenue"], 2) == month["revenue"]
