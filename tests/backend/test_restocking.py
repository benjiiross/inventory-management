"""
Tests for restocking order API endpoints and the demand cost/lead-time fields.
"""
from datetime import datetime

import pytest

from mock_data import restocking_orders


@pytest.fixture(autouse=True)
def clean_restocking_orders():
    """Restocking orders live in memory, so isolate every test."""
    restocking_orders.clear()
    yield
    restocking_orders.clear()


def post_order(client, items, **extra):
    return client.post("/api/restocking-orders", json={"items": items, **extra})


class TestDemandCostFields:
    """Demand forecasts must carry what the restocking tab needs."""

    def test_demand_has_cost_and_lead_time(self, client):
        data = client.get("/api/demand").json()
        assert len(data) > 0

        for forecast in data:
            assert isinstance(forecast["unit_cost"], (int, float))
            assert forecast["unit_cost"] > 0
            assert isinstance(forecast["lead_time_days"], int)
            assert forecast["lead_time_days"] >= 1

    def test_demand_psu_uses_inventory_cost(self, client):
        data = client.get("/api/demand").json()
        psu = next(f for f in data if f["item_sku"] == "PSU-501")
        assert psu["unit_cost"] == 18.99


class TestCreateRestockingOrder:
    """Test suite for POST /api/restocking-orders."""

    def test_create_order_computes_totals_server_side(self, client):
        items = [
            {"sku": "PSU-501", "quantity": 10, "unit_cost": 1},
            {"sku": "WDG-001", "quantity": 2},
        ]
        response = post_order(client, items, total_value=1)
        assert response.status_code == 201

        order = response.json()
        assert order["order_number"] == "RST-0001"
        assert order["status"] == "Submitted"
        assert order["total_value"] == round(10 * 18.99 + 2 * 42.5, 2)
        assert order["lead_time_days"] == 14

        by_sku = {line["sku"]: line for line in order["items"]}
        assert by_sku["PSU-501"]["unit_cost"] == 18.99
        assert by_sku["PSU-501"]["quantity"] == 10
        assert by_sku["WDG-001"]["name"] == "Industrial Widget Type A"

    def test_expected_delivery_is_order_date_plus_lead_time(self, client):
        order = post_order(client, [{"sku": "GSK-203", "quantity": 5}]).json()

        placed = datetime.fromisoformat(order["order_date"])
        expected = datetime.fromisoformat(order["expected_delivery"])
        assert (expected - placed).days == order["lead_time_days"] == 7

    def test_order_numbers_increment(self, client):
        first = post_order(client, [{"sku": "PSU-501", "quantity": 1}]).json()
        second = post_order(client, [{"sku": "PSU-501", "quantity": 1}]).json()
        assert first["order_number"] == "RST-0001"
        assert second["order_number"] == "RST-0002"
        assert first["id"] != second["id"]

    def test_empty_items_rejected(self, client):
        response = post_order(client, [])
        assert response.status_code == 422
        assert client.get("/api/restocking-orders").json() == []

    @pytest.mark.parametrize("quantity", [0, -5])
    def test_non_positive_quantity_rejected(self, client, quantity):
        response = post_order(client, [{"sku": "PSU-501", "quantity": quantity}])
        assert response.status_code == 422
        assert client.get("/api/restocking-orders").json() == []

    @pytest.mark.parametrize("quantity", [1_000_001, 10**400])
    def test_huge_quantity_rejected(self, client, quantity):
        response = post_order(client, [{"sku": "PSU-501", "quantity": quantity}])
        assert response.status_code == 422
        assert client.get("/api/restocking-orders").json() == []

    def test_unknown_sku_returns_404(self, client):
        response = post_order(client, [{"sku": "NOPE-999", "quantity": 1}])
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()
        assert client.get("/api/restocking-orders").json() == []

    def test_duplicate_sku_rejected(self, client):
        items = [
            {"sku": "PSU-501", "quantity": 1},
            {"sku": "PSU-501", "quantity": 2},
        ]
        response = post_order(client, items)
        assert response.status_code == 422
        assert client.get("/api/restocking-orders").json() == []


class TestListRestockingOrders:
    """Test suite for GET /api/restocking-orders."""

    def test_list_empty_by_default(self, client):
        response = client.get("/api/restocking-orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_list_is_newest_first(self, client):
        post_order(client, [{"sku": "PSU-501", "quantity": 1}])
        post_order(client, [{"sku": "WDG-001", "quantity": 1}])

        data = client.get("/api/restocking-orders").json()
        assert [o["order_number"] for o in data] == ["RST-0002", "RST-0001"]
