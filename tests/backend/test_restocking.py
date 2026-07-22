"""
Tests for the restocking API endpoint and the demand-forecast cost field
that powers budget-based restocking recommendations.
"""
import pytest


class TestDemandForecastCost:
    """The Restocking tab relies on estimated_unit_cost being present on forecasts."""

    def test_demand_forecasts_include_estimated_unit_cost(self, client):
        """Every demand forecast must expose a numeric estimated_unit_cost."""
        response = client.get("/api/demand")
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0

        for forecast in data:
            assert "estimated_unit_cost" in forecast
            assert isinstance(forecast["estimated_unit_cost"], (int, float))
            assert forecast["estimated_unit_cost"] > 0


class TestRestockingEndpoints:
    """Test suite for the POST /api/restocking/orders endpoint."""

    def _sample_payload(self):
        return {
            "items": [
                {"sku": "WDG-001", "name": "Industrial Widget Type A",
                 "quantity": 150, "unit_price": 12.5},
                {"sku": "GSK-203", "name": "High-Temperature Gasket",
                 "quantity": 100, "unit_price": 4.25},
            ],
            "budget": 50000,
        }

    def test_create_restock_order_returns_201(self, client):
        """Submitting a restock order returns 201 with a well-formed Order."""
        response = client.post("/api/restocking/orders", json=self._sample_payload())
        assert response.status_code == 201

        order = response.json()
        # Core Order shape
        for field in ("id", "order_number", "customer", "items", "status",
                      "order_date", "expected_delivery", "total_value", "lead_time_days"):
            assert field in order

        assert order["status"] == "Submitted"
        assert order["lead_time_days"] == 14
        assert order["order_number"].startswith("ORD-2025-")
        assert isinstance(order["items"], list) and len(order["items"]) == 2

    def test_create_restock_order_total_value(self, client):
        """total_value must equal sum(quantity * unit_price) over the items."""
        payload = self._sample_payload()
        response = client.post("/api/restocking/orders", json=payload)
        assert response.status_code == 201

        expected_total = sum(i["quantity"] * i["unit_price"] for i in payload["items"])
        assert abs(response.json()["total_value"] - expected_total) < 0.01

    def test_create_restock_order_lead_time_matches_dates(self, client):
        """expected_delivery should be lead_time_days after order_date."""
        from datetime import datetime

        response = client.post("/api/restocking/orders", json=self._sample_payload())
        order = response.json()

        order_date = datetime.fromisoformat(order["order_date"])
        expected_delivery = datetime.fromisoformat(order["expected_delivery"])
        delta_days = round((expected_delivery - order_date).total_seconds() / 86400)
        assert delta_days == order["lead_time_days"] == 14

    def test_submitted_order_appears_in_orders_list(self, client):
        """A submitted restock order must show up in GET /api/orders."""
        created = client.post("/api/restocking/orders", json=self._sample_payload()).json()

        response = client.get("/api/orders")
        assert response.status_code == 200
        ids = [o["id"] for o in response.json()]
        assert created["id"] in ids

        # And it carries the Submitted status so the UI can section it off
        submitted = [o for o in response.json() if o["id"] == created["id"]][0]
        assert submitted["status"] == "Submitted"

    def test_create_restock_order_empty_items_rejected(self, client):
        """An order with no items is a 400 bad request."""
        response = client.post("/api/restocking/orders", json={"items": [], "budget": 1000})
        assert response.status_code == 400
        assert "detail" in response.json()

    def test_create_restock_order_missing_items_validation_error(self, client):
        """Omitting the required items field is a 422 validation error."""
        response = client.post("/api/restocking/orders", json={"budget": 1000})
        assert response.status_code == 422
