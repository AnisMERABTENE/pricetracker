"""Shared test fixtures for PriceTracker test suite."""

from __future__ import annotations

import tempfile
from datetime import datetime

import pytest

from src.models.product import Alert, AlertType, PriceRecord, Product
from src.storage.database import PriceDatabase


@pytest.fixture
def sample_product() -> Product:
    """Create a sample product for testing."""
    return Product(
        name="Test Headphones",
        url="https://www.amazon.fr/dp/B0TEST12345",
        target_price=150.00,
        currency="EUR",
    )


@pytest.fixture
def sample_product_ebay() -> Product:
    """Create a sample eBay product for testing."""
    return Product(
        name="Test Laptop",
        url="https://www.ebay.fr/itm/9876543210",
        target_price=800.00,
        currency="EUR",
    )


@pytest.fixture
def sample_product_leboncoin() -> Product:
    """Create a sample Leboncoin product for testing."""
    return Product(
        name="Test iPhone",
        url="https://www.leboncoin.fr/telephones/1234567890.htm",
        target_price=500.00,
        currency="EUR",
    )


@pytest.fixture
def sample_price_record(sample_product: Product) -> PriceRecord:
    """Create a sample price record for testing."""
    return PriceRecord(
        product_id=sample_product.product_id,
        price=179.99,
        currency="EUR",
        timestamp=datetime(2024, 6, 15, 14, 30),
        available=True,
        source="AmazonScraper",
    )


@pytest.fixture
def sample_alert(sample_product: Product) -> Alert:
    """Create a sample alert for testing."""
    return Alert(
        product=sample_product,
        alert_type=AlertType.PRICE_DROP,
        current_price=139.99,
        previous_price=179.99,
        target_price=150.00,
    )


@pytest.fixture
def temp_database() -> PriceDatabase:
    """Create a temporary database for testing."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db = PriceDatabase(f.name)
    return db
