"""Data models for PriceTracker.

Defines the core domain objects used throughout the application:
products to track, price history records, and alert configurations.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
from urllib.parse import urlparse

# Only allow HTTP/HTTPS schemes to prevent javascript:, file:, data: attacks
_ALLOWED_SCHEMES = {"http", "https"}


class AlertType(Enum):
    """Types of price alerts that can be triggered."""

    PRICE_DROP = "price_drop"
    TARGET_REACHED = "target_reached"
    PRICE_CHANGE = "price_change"
    BACK_IN_STOCK = "back_in_stock"


@dataclass
class Product:
    """A product being tracked for price changes.

    Attributes:
        name: Human-readable product name.
        url: Direct URL to the product page.
        target_price: Alert threshold - notify when price drops below this.
        currency: Price currency code (EUR, USD).
        product_id: Unique identifier derived from the URL hash.
    """

    name: str
    url: str
    target_price: float
    currency: str = "EUR"
    product_id: str = field(default="", init=False)

    def __post_init__(self) -> None:
        # Security: validate URL scheme before any processing.
        # This prevents injection of javascript:, file:, data: URIs
        # that could be exploited when passed to Selenium's driver.get().
        self._validate_url()

        # Generate a unique, deterministic ID from the URL.
        # Using MD5 hash (truncated to 12 chars) ensures:
        # - Same URL always produces the same ID (idempotent)
        # - Different URLs produce different IDs (collision-resistant)
        # - IDs are short enough for display and database indexing
        self.product_id = hashlib.md5(self.url.encode()).hexdigest()[:12]

    def _validate_url(self) -> None:
        """Validate that the URL uses an allowed scheme and has a valid host.

        Raises:
            ValueError: If the URL scheme is not http/https or host is missing.
        """
        parsed = urlparse(self.url)

        if parsed.scheme not in _ALLOWED_SCHEMES:
            raise ValueError(
                f"Invalid URL scheme '{parsed.scheme}' for '{self.url}'. "
                f"Only {_ALLOWED_SCHEMES} are allowed."
            )

        if not parsed.netloc:
            raise ValueError(f"Invalid URL '{self.url}': missing hostname.")

    @property
    def domain(self) -> str:
        """Extract the domain name from the product URL."""
        return urlparse(self.url).netloc.replace("www.", "")

    def __repr__(self) -> str:
        return f"Product(name='{self.name}', domain='{self.domain}', target={self.target_price}{self.currency})"


@dataclass
class PriceRecord:
    """A single price observation for a product at a point in time.

    Attributes:
        product_id: Reference to the tracked product.
        price: The observed price value.
        currency: Currency code for the price.
        timestamp: When the price was recorded.
        available: Whether the product was in stock.
        source: The scraper that collected this data.
    """

    product_id: str
    price: float
    currency: str
    timestamp: datetime = field(default_factory=datetime.now)
    available: bool = True
    source: str = ""

    @property
    def formatted_price(self) -> str:
        """Return a human-readable price string."""
        symbols = {"EUR": "\u20ac", "USD": "$", "GBP": "\u00a3"}
        symbol = symbols.get(self.currency, self.currency)
        return f"{self.price:.2f} {symbol}"


@dataclass
class Alert:
    """An alert generated when a price condition is met.

    Attributes:
        product: The product that triggered the alert.
        alert_type: The type of condition that was met.
        current_price: Price at the time of the alert.
        previous_price: Last known price before the change.
        target_price: The user's target price threshold.
        timestamp: When the alert was generated.
        message: Human-readable alert description.
    """

    product: Product
    alert_type: AlertType
    current_price: float
    previous_price: Optional[float]
    target_price: float
    timestamp: datetime = field(default_factory=datetime.now)
    message: str = ""

    def __post_init__(self) -> None:
        if not self.message:
            self.message = self._build_message()

    def _build_message(self) -> str:
        """Generate a descriptive alert message based on alert type."""
        symbols = {"EUR": "\u20ac", "USD": "$", "GBP": "\u00a3"}
        symbol = symbols.get(self.product.currency, self.product.currency)

        if self.alert_type == AlertType.TARGET_REACHED:
            return (
                f"\U0001f3af {self.product.name} has reached your target price!\n"
                f"Current: {self.current_price:.2f} {symbol} "
                f"(target: {self.target_price:.2f} {symbol})"
            )

        if self.alert_type == AlertType.PRICE_DROP and self.previous_price:
            drop = self.previous_price - self.current_price
            pct = (drop / self.previous_price) * 100
            return (
                f"\U0001f4c9 Price drop on {self.product.name}!\n"
                f"{self.previous_price:.2f} {symbol} \u2192 {self.current_price:.2f} {symbol} "
                f"(-{drop:.2f} {symbol}, -{pct:.1f}%)"
            )

        if self.alert_type == AlertType.BACK_IN_STOCK:
            return f"\u2705 {self.product.name} is back in stock at {self.current_price:.2f} {symbol}!"

        return f"\U0001f514 Price update for {self.product.name}: {self.current_price:.2f} {symbol}"
