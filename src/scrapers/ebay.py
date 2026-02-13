"""eBay price scraper.

Extracts product prices and availability from eBay listing pages
using Selenium with support for auction and fixed-price formats.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from src.scrapers.base import ScraperBase

logger = logging.getLogger(__name__)


class EbayScraper(ScraperBase):
    """Scraper for eBay product listings (ebay.fr, ebay.com).

    Supports both fixed-price ("Buy It Now") and auction-style listings,
    extracting the current price and stock availability.

    Example:
        >>> with EbayScraper(headless=True) as scraper:
        ...     record = scraper.scrape(product)
        ...     print(record.formatted_price)
    """

    SUPPORTED_DOMAINS = ["ebay.fr", "ebay.com", "ebay.de", "ebay.co.uk"]

    # Selectors for eBay price elements, ordered by priority
    PRICE_SELECTORS = [
        "div.x-price-primary span.ux-textspans",
        "#prcIsum",
        "#prcIsum_bidPrice",
        ".x-bin-price__content .ux-textspans",
        "#mm-saleDscPrc",
        "span[itemprop='price']",
        ".vi-price .notranslate",
    ]

    def _extract_price(self, url: str) -> Optional[float]:
        """Extract the current price from an eBay listing page.

        Handles both fixed-price and auction listings.
        For auctions, returns the current bid price.

        Args:
            url: eBay listing page URL.

        Returns:
            The listing price as a float, or None if not found.
        """
        driver = self._get_driver()
        driver.get(url)
        self._random_delay(2.0, 3.5)

        # Handle cookie consent
        self._dismiss_cookie_banner()

        for selector in self.PRICE_SELECTORS:
            try:
                element = self._wait().until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, selector))
                )
                raw_text = element.text.strip()

                if raw_text:
                    price = self._parse_price(raw_text)
                    if price:
                        logger.debug("[eBay] Extracted price %.2f from selector '%s'", price, selector)
                        return price

            except Exception:
                continue

        # Fallback: try itemprop metadata
        return self._extract_price_from_meta(driver)

    def _extract_availability(self, url: str) -> bool:
        """Check if the eBay listing is active and available.

        Args:
            url: eBay listing page URL (page should already be loaded).

        Returns:
            True if the listing is active and the item can be purchased.
        """
        driver = self._get_driver()

        # Check for "ended" listing indicators
        ended_selectors = [
            ".vi-bids-cnt-end",
            "#msgPanel .ended",
            ".d-statusmessage",
        ]
        for selector in ended_selectors:
            try:
                el = driver.find_element(By.CSS_SELECTOR, selector)
                text = el.text.strip().lower()
                if any(kw in text for kw in ["terminé", "ended", "sold", "vendu"]):
                    return False
            except Exception:
                continue

        # Check for quantity available
        try:
            qty_el = driver.find_element(By.CSS_SELECTOR, "#qtySubTxt, .d-quantity__availability")
            text = qty_el.text.strip().lower()
            if "0" in text or "indisponible" in text or "unavailable" in text:
                return False
        except Exception:
            pass

        return True

    def _dismiss_cookie_banner(self) -> None:
        """Attempt to close eBay's cookie consent popup."""
        try:
            btn = self._get_driver().find_element(By.CSS_SELECTOR, "#gdpr-banner-accept")
            btn.click()
            self._random_delay(0.5, 1.0)
            logger.debug("[eBay] Dismissed cookie banner")
        except Exception:
            pass

    @staticmethod
    def _parse_price(raw_text: str) -> Optional[float]:
        """Parse an eBay price string into a float.

        Handles formats like:
        - "EUR 29,99"
        - "29,99 EUR"
        - "US $29.99"
        - "29,99 €"

        Args:
            raw_text: The raw price text from the page.

        Returns:
            The price as a float, or None if parsing fails.
        """
        cleaned = raw_text.replace("\u00a0", " ").strip()
        cleaned = re.sub(r"(EUR|USD|GBP|US\s*\$|[€$£])", "", cleaned).strip()

        # Extract numeric part
        match = re.search(
            r"(\d{1,3}(?:[.\s]\d{3})*,\d{2}|\d{1,3}(?:[,\s]\d{3})*\.\d{2}|\d+[,.]?\d*)",
            cleaned,
        )
        if not match:
            return None

        price_str = match.group(1).replace(" ", "")

        # Handle European vs US format
        if "," in price_str and "." in price_str:
            if price_str.rindex(",") > price_str.rindex("."):
                price_str = price_str.replace(".", "").replace(",", ".")
            else:
                price_str = price_str.replace(",", "")
        elif "," in price_str:
            parts = price_str.split(",")
            if len(parts[-1]) == 2:
                price_str = price_str.replace(",", ".")
            else:
                price_str = price_str.replace(",", "")

        try:
            return float(price_str)
        except ValueError:
            return None

    @staticmethod
    def _extract_price_from_meta(driver) -> Optional[float]:
        """Fallback: extract price from structured data / meta tags.

        Args:
            driver: The active Selenium WebDriver.

        Returns:
            The price from meta tags, or None.
        """
        try:
            el = driver.find_element(By.CSS_SELECTOR, "span[itemprop='price']")
            content = el.get_attribute("content")
            if content:
                return float(content)
        except Exception:
            pass

        try:
            el = driver.find_element(By.CSS_SELECTOR, "meta[itemprop='price']")
            content = el.get_attribute("content")
            if content:
                return float(content)
        except Exception:
            pass

        return None
