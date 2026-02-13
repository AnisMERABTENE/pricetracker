"""Tests for scraper modules.

Tests price parsing logic, factory routing, and domain matching
without requiring actual browser sessions.
"""

from __future__ import annotations

import pytest

from src.models.product import Product
from src.scrapers import ScraperFactory
from src.scrapers.amazon import AmazonScraper
from src.scrapers.ebay import EbayScraper
from src.scrapers.leboncoin import LeboncoinScraper


class TestAmazonPriceParser:
    """Test Amazon price string parsing."""

    @pytest.mark.parametrize("raw_text, expected", [
        ("29,99", 29.99),
        ("29.99", 29.99),
        ("1 299,99 \u20ac", 1299.99),
        ("29,99\u00a0\u20ac", 29.99),
        ("$149.00", 149.00),
        ("EUR 29,99", 29.99),
        ("1.299,99", 1299.99),
        ("1,299.99", 1299.99),
    ])
    def test_parse_price_valid(self, raw_text: str, expected: float) -> None:
        result = AmazonScraper._parse_price(raw_text)
        assert result is not None
        assert abs(result - expected) < 0.01

    @pytest.mark.parametrize("raw_text", [
        "",
        "N/A",
        "Indisponible",
        "See price in cart",
    ])
    def test_parse_price_invalid(self, raw_text: str) -> None:
        result = AmazonScraper._parse_price(raw_text)
        assert result is None

    def test_extract_price_from_source(self) -> None:
        html = '<script>{"priceAmount":"29.99","currency":"EUR"}</script>'
        result = AmazonScraper._extract_price_from_source(html)
        assert result == 29.99


class TestEbayPriceParser:
    """Test eBay price string parsing."""

    @pytest.mark.parametrize("raw_text, expected", [
        ("EUR 29,99", 29.99),
        ("29,99 EUR", 29.99),
        ("US $149.00", 149.00),
        ("29,99\u00a0\u20ac", 29.99),
        ("1 299,99 EUR", 1299.99),
    ])
    def test_parse_price_valid(self, raw_text: str, expected: float) -> None:
        result = EbayScraper._parse_price(raw_text)
        assert result is not None
        assert abs(result - expected) < 0.01


class TestLeboncoinPriceParser:
    """Test Leboncoin price string parsing."""

    @pytest.mark.parametrize("raw_text, expected", [
        ("150 \u20ac", 150.0),
        ("29 990 \u20ac", 29990.0),
        ("1 200,50 \u20ac", 1200.50),
        ("50\u00a0\u20ac", 50.0),
    ])
    def test_parse_price_valid(self, raw_text: str, expected: float) -> None:
        result = LeboncoinScraper._parse_price(raw_text)
        assert result is not None
        assert abs(result - expected) < 0.01

    def test_extract_price_from_source(self) -> None:
        html = '{"price":"299.99","currency":"EUR"}'
        result = LeboncoinScraper._extract_price_from_source(html)
        assert result == 299.99

    def test_extract_price_cents(self) -> None:
        html = '{"price_cents":29999}'
        result = LeboncoinScraper._extract_price_from_source(html)
        assert result is not None
        assert abs(result - 299.99) < 0.01


class TestScraperFactory:
    """Test the scraper factory routing logic."""

    def test_get_scraper_amazon(self) -> None:
        factory = ScraperFactory.__new__(ScraperFactory)
        factory.headless = True
        factory.timeout = 30
        factory._instances = {}

        scraper = factory.get_scraper("https://www.amazon.fr/dp/B0TEST12345")
        assert isinstance(scraper, AmazonScraper)
        scraper.close()

    def test_get_scraper_ebay(self) -> None:
        factory = ScraperFactory.__new__(ScraperFactory)
        factory.headless = True
        factory.timeout = 30
        factory._instances = {}

        scraper = factory.get_scraper("https://www.ebay.fr/itm/123456789")
        assert isinstance(scraper, EbayScraper)
        scraper.close()

    def test_get_scraper_leboncoin(self) -> None:
        factory = ScraperFactory.__new__(ScraperFactory)
        factory.headless = True
        factory.timeout = 30
        factory._instances = {}

        scraper = factory.get_scraper("https://www.leboncoin.fr/telephones/123.htm")
        assert isinstance(scraper, LeboncoinScraper)
        scraper.close()

    def test_get_scraper_unknown_domain(self) -> None:
        factory = ScraperFactory.__new__(ScraperFactory)
        factory.headless = True
        factory.timeout = 30
        factory._instances = {}

        scraper = factory.get_scraper("https://www.unknown-shop.com/item/123")
        assert scraper is None

    def test_get_supported_domains(self) -> None:
        domains = ScraperFactory.get_supported_domains()
        assert "amazon.fr" in domains
        assert "ebay.fr" in domains
        assert "leboncoin.fr" in domains

    def test_factory_caches_instances(self) -> None:
        factory = ScraperFactory.__new__(ScraperFactory)
        factory.headless = True
        factory.timeout = 30
        factory._instances = {}

        scraper1 = factory.get_scraper("https://www.amazon.fr/dp/B0TEST1")
        scraper2 = factory.get_scraper("https://www.amazon.fr/dp/B0TEST2")
        assert scraper1 is scraper2
        factory.close_all()
