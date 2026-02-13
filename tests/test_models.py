"""Tests for data models.

Tests Product, PriceRecord, and Alert model behavior,
including ID generation, formatting, and message building.
"""

from __future__ import annotations

from src.models.product import Alert, AlertType, PriceRecord, Product


class TestProduct:
    """Test Product model."""

    def test_product_id_generated_from_url(self) -> None:
        product = Product("Test", "https://amazon.fr/dp/B0TEST", 100.0)
        assert product.product_id != ""
        assert len(product.product_id) == 12

    def test_same_url_same_id(self) -> None:
        p1 = Product("Name A", "https://amazon.fr/dp/B0TEST", 100.0)
        p2 = Product("Name B", "https://amazon.fr/dp/B0TEST", 200.0)
        assert p1.product_id == p2.product_id

    def test_different_url_different_id(self) -> None:
        p1 = Product("Test", "https://amazon.fr/dp/B0TEST1", 100.0)
        p2 = Product("Test", "https://amazon.fr/dp/B0TEST2", 100.0)
        assert p1.product_id != p2.product_id

    def test_domain_extraction(self) -> None:
        product = Product("Test", "https://www.amazon.fr/dp/test", 100.0)
        assert product.domain == "amazon.fr"

    def test_default_currency(self) -> None:
        product = Product("Test", "https://example.com", 100.0)
        assert product.currency == "EUR"


class TestPriceRecord:
    """Test PriceRecord model."""

    def test_formatted_price_eur(self) -> None:
        record = PriceRecord(product_id="test", price=29.99, currency="EUR")
        assert record.formatted_price == "29.99 \u20ac"

    def test_formatted_price_usd(self) -> None:
        record = PriceRecord(product_id="test", price=149.00, currency="USD")
        assert record.formatted_price == "149.00 $"

    def test_default_available(self) -> None:
        record = PriceRecord(product_id="test", price=50.0, currency="EUR")
        assert record.available is True


class TestAlert:
    """Test Alert model and message generation."""

    def test_target_reached_message(self) -> None:
        product = Product("Headphones", "https://example.com", 100.0)
        alert = Alert(
            product=product,
            alert_type=AlertType.TARGET_REACHED,
            current_price=95.0,
            previous_price=120.0,
            target_price=100.0,
        )
        assert "target" in alert.message.lower()
        assert "95.00" in alert.message

    def test_price_drop_message(self) -> None:
        product = Product("Laptop", "https://example.com", 800.0)
        alert = Alert(
            product=product,
            alert_type=AlertType.PRICE_DROP,
            current_price=750.0,
            previous_price=900.0,
            target_price=800.0,
        )
        assert "750.00" in alert.message
        assert "900.00" in alert.message
        assert "%" in alert.message

    def test_back_in_stock_message(self) -> None:
        product = Product("Phone", "https://example.com", 500.0)
        alert = Alert(
            product=product,
            alert_type=AlertType.BACK_IN_STOCK,
            current_price=499.0,
            previous_price=None,
            target_price=500.0,
        )
        assert "back in stock" in alert.message.lower()
