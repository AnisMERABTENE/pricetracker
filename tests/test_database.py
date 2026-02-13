"""Tests for the SQLite storage layer.

Tests database operations including CRUD, history queries,
and CSV export functionality.
"""

from __future__ import annotations

import tempfile
from datetime import datetime

import pytest

from src.models.product import PriceRecord
from src.storage.database import PriceDatabase


@pytest.fixture
def db() -> PriceDatabase:
    """Create a fresh temporary database for each test."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        return PriceDatabase(f.name)


class TestPriceDatabase:
    """Test database operations."""

    def test_save_and_retrieve_price(self, db: PriceDatabase) -> None:
        record = PriceRecord(
            product_id="test123",
            price=29.99,
            currency="EUR",
            timestamp=datetime.now(),
            source="TestScraper",
        )
        db.save_price(record)

        latest = db.get_latest_price("test123")
        assert latest is not None
        assert latest.price == 29.99
        assert latest.currency == "EUR"
        assert latest.source == "TestScraper"

    def test_get_latest_returns_none_for_unknown(self, db: PriceDatabase) -> None:
        result = db.get_latest_price("nonexistent")
        assert result is None

    def test_get_latest_returns_most_recent(self, db: PriceDatabase) -> None:
        for i, price in enumerate([100.0, 95.0, 89.99]):
            db.save_price(PriceRecord(
                product_id="test123",
                price=price,
                currency="EUR",
                timestamp=datetime(2024, 6, 15 + i),
            ))

        latest = db.get_latest_price("test123")
        assert latest is not None
        assert latest.price == 89.99

    def test_get_price_history(self, db: PriceDatabase) -> None:
        for i in range(5):
            db.save_price(PriceRecord(
                product_id="test123",
                price=100.0 - i * 5,
                currency="EUR",
                timestamp=datetime(2024, 6, 10 + i),
            ))

        history = db.get_price_history("test123", limit=3)
        assert len(history) == 3
        assert history[0].price == 80.0  # Most recent first

    def test_get_price_history_with_since(self, db: PriceDatabase) -> None:
        for i in range(5):
            db.save_price(PriceRecord(
                product_id="test123",
                price=100.0 - i,
                currency="EUR",
                timestamp=datetime(2024, 6, 10 + i),
            ))

        history = db.get_price_history(
            "test123",
            since=datetime(2024, 6, 13),
        )
        assert len(history) == 2  # Only June 13 and 14

    def test_get_lowest_price(self, db: PriceDatabase) -> None:
        prices = [120.0, 95.0, 110.0, 85.0, 99.0]
        for i, price in enumerate(prices):
            db.save_price(PriceRecord(
                product_id="test123",
                price=price,
                currency="EUR",
                timestamp=datetime(2024, 6, 10 + i),
            ))

        lowest = db.get_lowest_price("test123")
        assert lowest is not None
        assert lowest.price == 85.0

    def test_get_tracked_product_ids(self, db: PriceDatabase) -> None:
        for pid in ["prod_a", "prod_b", "prod_c"]:
            db.save_price(PriceRecord(
                product_id=pid,
                price=50.0,
                currency="EUR",
            ))

        ids = db.get_tracked_product_ids()
        assert set(ids) == {"prod_a", "prod_b", "prod_c"}

    def test_get_record_count(self, db: PriceDatabase) -> None:
        for _ in range(3):
            db.save_price(PriceRecord(product_id="a", price=10.0, currency="EUR"))
        for _ in range(2):
            db.save_price(PriceRecord(product_id="b", price=20.0, currency="EUR"))

        assert db.get_record_count() == 5
        assert db.get_record_count("a") == 3
        assert db.get_record_count("b") == 2

    def test_export_to_csv(self, db: PriceDatabase) -> None:
        for i in range(3):
            db.save_price(PriceRecord(
                product_id="test123",
                price=100.0 + i,
                currency="EUR",
                timestamp=datetime(2024, 6, 10 + i),
            ))

        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
            count = db.export_to_csv(f.name, product_id="test123")

        assert count == 3
