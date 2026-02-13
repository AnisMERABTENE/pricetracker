"""Scraper package with factory for automatic scraper selection.

Provides a ScraperFactory that maps product URLs to the appropriate
scraper implementation based on domain matching.
"""

from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import urlparse

from src.scrapers.amazon import AmazonScraper
from src.scrapers.base import ScraperBase
from src.scrapers.ebay import EbayScraper
from src.scrapers.leboncoin import LeboncoinScraper

logger = logging.getLogger(__name__)

# Registry of all available scrapers
_SCRAPER_CLASSES: list[type[ScraperBase]] = [
    AmazonScraper,
    EbayScraper,
    LeboncoinScraper,
]


class ScraperFactory:
    """Factory that creates the appropriate scraper for a given URL.

    Maintains a cache of scraper instances to avoid creating
    multiple browser sessions for the same domain.

    Example:
        >>> factory = ScraperFactory(headless=True)
        >>> scraper = factory.get_scraper("https://www.amazon.fr/dp/...")
        >>> record = scraper.scrape(product)
        >>> factory.close_all()
    """

    def __init__(self, headless: bool = True, timeout: int = 30) -> None:
        self.headless = headless
        self.timeout = timeout
        self._instances: dict[str, ScraperBase] = {}

    def get_scraper(self, url: str) -> Optional[ScraperBase]:
        """Get the appropriate scraper instance for a product URL.

        Returns a cached instance if one exists for the same domain,
        or creates a new one. Returns None if the domain is not supported.

        Security: validates URL scheme before creating any scraper to prevent
        navigation to javascript:, file:, or data: URIs via Selenium.

        Args:
            url: The product page URL.

        Returns:
            A scraper instance, or None if the domain is not supported.
        """
        parsed = urlparse(url)

        # Security: only allow http/https to prevent arbitrary protocol navigation
        if parsed.scheme not in ("http", "https"):
            logger.warning("Blocked unsafe URL scheme '%s' for URL: %s", parsed.scheme, url)
            return None

        domain = parsed.netloc.replace("www.", "")

        # Return cached instance if available
        if domain in self._instances:
            return self._instances[domain]

        # Find matching scraper class
        for scraper_cls in _SCRAPER_CLASSES:
            if domain in scraper_cls.SUPPORTED_DOMAINS:
                instance = scraper_cls(headless=self.headless, timeout=self.timeout)
                self._instances[domain] = instance
                logger.info("Created %s for domain '%s'", scraper_cls.__name__, domain)
                return instance

        logger.warning("No scraper available for domain '%s'", domain)
        return None

    @staticmethod
    def get_supported_domains() -> list[str]:
        """List all domains supported by available scrapers.

        Returns:
            A flat list of all supported domain strings.
        """
        domains = []
        for cls in _SCRAPER_CLASSES:
            domains.extend(cls.SUPPORTED_DOMAINS)
        return domains

    def close_all(self) -> None:
        """Close all cached scraper instances and their browsers."""
        for domain, scraper in self._instances.items():
            logger.debug("Closing scraper for '%s'", domain)
            scraper.close()
        self._instances.clear()

    def __enter__(self) -> ScraperFactory:
        return self

    def __exit__(self, *args: object) -> None:
        self.close_all()


__all__ = [
    "ScraperFactory",
    "ScraperBase",
    "AmazonScraper",
    "EbayScraper",
    "LeboncoinScraper",
]
