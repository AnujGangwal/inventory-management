"""
Tests for the reports API endpoints (quarterly performance and monthly trends),
including the global-filter support (warehouse/category/status/month) that keeps
the Reports page in sync with the rest of the app.
"""


# Orders counted by the quarterly report must fall within a 2025 quarter.
def _in_2025_quarter(order):
    return order.get("order_date", "").startswith("2025-")


class TestQuarterlyReport:
    """Test suite for GET /api/reports/quarterly."""

    def test_get_quarterly_returns_200_and_structure(self, client):
        """Quarterly report returns a list of well-formed quarter summaries."""
        response = client.get("/api/reports/quarterly")
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0

        for q in data:
            for field in ("quarter", "total_orders", "total_revenue",
                          "avg_order_value", "fulfillment_rate"):
                assert field in q
            assert q["quarter"].startswith("Q")
            assert isinstance(q["total_orders"], int)
            assert isinstance(q["total_revenue"], (int, float))
            assert 0 <= q["fulfillment_rate"] <= 100

    def test_quarterly_avg_order_value_calculation(self, client):
        """avg_order_value must equal total_revenue / total_orders per quarter."""
        data = client.get("/api/reports/quarterly").json()
        for q in data:
            if q["total_orders"] > 0:
                expected = q["total_revenue"] / q["total_orders"]
                assert abs(q["avg_order_value"] - expected) < 0.01

    def test_quarterly_respects_warehouse_filter(self, client):
        """A warehouse filter narrows the quarterly totals to matching orders."""
        warehouse = "San Francisco"
        report = client.get(f"/api/reports/quarterly?warehouse={warehouse}").json()

        # Cross-validate against the orders endpoint with the same filter
        filtered_orders = client.get(f"/api/orders?warehouse={warehouse}").json()
        expected_orders = sum(1 for o in filtered_orders if _in_2025_quarter(o))

        assert sum(q["total_orders"] for q in report) == expected_orders

    def test_quarterly_filter_reduces_or_equals_unfiltered(self, client):
        """Filtering can never produce more orders than the unfiltered report."""
        unfiltered = client.get("/api/reports/quarterly").json()
        filtered = client.get("/api/reports/quarterly?warehouse=Tokyo").json()

        assert sum(q["total_orders"] for q in filtered) <= \
            sum(q["total_orders"] for q in unfiltered)


class TestMonthlyTrendsReport:
    """Test suite for GET /api/reports/monthly-trends."""

    def test_get_monthly_returns_200_and_structure(self, client):
        """Monthly trends returns a list of well-formed, chronologically sorted months."""
        response = client.get("/api/reports/monthly-trends")
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0

        for m in data:
            for field in ("month", "order_count", "revenue", "delivered_count"):
                assert field in m
            assert len(m["month"]) == 7 and m["month"][4] == "-"  # YYYY-MM

        # Sorted ascending by month
        assert data == sorted(data, key=lambda m: m["month"])

    def test_monthly_totals_match_all_orders(self, client):
        """Unfiltered monthly totals must reconcile with the full orders list."""
        monthly = client.get("/api/reports/monthly-trends").json()
        orders = client.get("/api/orders").json()

        assert sum(m["order_count"] for m in monthly) == len(orders)
        assert abs(sum(m["revenue"] for m in monthly) -
                   sum(o["total_value"] for o in orders)) < 0.01

    def test_monthly_respects_status_filter(self, client):
        """A status filter narrows monthly revenue to matching orders."""
        status = "Delivered"
        monthly = client.get(f"/api/reports/monthly-trends?status={status}").json()
        filtered_orders = client.get(f"/api/orders?status={status}").json()

        assert sum(m["order_count"] for m in monthly) == len(filtered_orders)
        assert abs(sum(m["revenue"] for m in monthly) -
                   sum(o["total_value"] for o in filtered_orders)) < 0.01

    def test_monthly_respects_month_filter(self, client):
        """A month filter restricts trends to that single month."""
        month = "2025-01"
        monthly = client.get(f"/api/reports/monthly-trends?month={month}").json()

        # Every returned bucket must be the requested month
        for m in monthly:
            assert m["month"] == month
