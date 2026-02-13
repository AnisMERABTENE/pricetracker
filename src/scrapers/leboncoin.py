"""Leboncoin price scraper.

Extracts product prices and availability from Leboncoin classified ads
using Selenium to handle their JavaScript-heavy frontend.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from src.scrapers.base import ScraperBase

logger = logging.getLogger(__name__)


class LeboncoinScraper(ScraperBase):
    """Scraper for Leboncoin classified ad listings.

    Handles Leboncoin's SPA architecture and anti-bot protections.
    Extracts price from individual ad pages.

    Example:
        >>> with LeboncoinScraper(headless=True) as scraper:
        ...     record = scraper.scrape(product)
        ...     print(record.formatted_price)
    """

    SUPPORTED_DOMAINS = ["leboncoin.fr"]

    # Leboncoin is a React SPA that frequently changes its CSS class names.
    # We use a mix of stable data-qa/data-testid attributes and class-based
    # selectors to maximize compatibility across layout versions.
    PRICE_SELECTORS = [
        "[data-qa-id='adview_price'] span",             # Stable QA attribute (primary)
        "[data-qa-id='adview_price'] div",               # Alternate container
        ".styles_AdviewContent__price span",             # CSS module class (may rotate)
        "span[data-testid='ad-price']",                  # Test attribute (stable)
        "p[data-testid='ad-price']",                     # Alternate tag
        ".text-headline-2",                              # Typography class fallback
    ]

    def _extract_price(self, url: str) -> Optional[float]:
        """Extract the price from a Leboncoin ad page.

        Navigates to the listing and searches for price elements
        using multiple selectors to handle layout variations.

        Args:
            url: Leboncoin listing page URL.

        Returns:
            The listed price as a float, or None if not found.
        """
        driver = self._get_driver()
        driver.get(url)
        self._random_delay(2.5, 4.5)

        # Handle cookie consent
        self._dismiss_cookie_banner()

        # Wait for main content to load
        try:
            self._wait().until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "body"))
            )
        except Exception:
            logger.warning("[Leboncoin] Page load timeout for %s", url)

        self._random_delay(1.0, 2.0)

        for selector in self.PRICE_SELECTORS:
            try:
                elements = driver.find_elements(By.CSS_SELECTOR, selector)
                for element in elements:
                    raw_text = element.text.strip()
                    if raw_text:
                        price = self._parse_price(raw_text)
                        if price:
                            logger.debug(
                                "[Leboncoin] Extracted price %.2f from selector '%s'",
                                price, selector,
                            )
                            return price
            except Exception:
                continue

        # Fallback: search page source
        return self._extract_price_from_source(driver.page_source)

    def _extract_availability(self, url: str) -> bool:
        """Check if the Leboncoin ad is still active.

        An ad is considered unavailable if it shows a "sold" or
        "expired" banner, or if the page returns a 404-like state.

        Args:
            url: Leboncoin listing page URL (page should already be loaded).

        Returns:
            True if the ad is still active and available.
        """
        driver = self._get_driver()

        # Check for "ad removed" or "sold" indicators
        unavailable_indicators = [
            "[data-qa-id='adview_sold']",
            ".styles_AdviewContent__expired",
            "[data-testid='ad-sold-banner']",
        ]
        for selector in unavailable_indicators:
            try:
                el = driver.find_element(By.CSS_SELECTOR, selector)
                if el.is_displayed():
                    return False
            except Exception:
                continue

        # Check page title for 404 or expired markers
        title = driver.title.lower()
        if any(kw in title for kw in ["page introuvable", "annonce expirée", "404"]):
            return False

        return True

    def _dismiss_cookie_banner(self) -> None:
        """Attempt to close Leboncoin's cookie consent popup.

        Leboncoin uses Didomi as their consent management platform (CMP).
        We try the "Accept" button first for a clean dismissal.
        """
        cookie_selectors = [
            "#didomi-notice-agree-button",               # Didomi "Accept All" button
            "button[aria-label='Accepter & Fermer']",    # French aria-label variant
            ".didomi-continue-without-agreeing",         # "Continue without accepting"
        ]
        driver = self._get_driver()

        for selector in cookie_selectors:
            try:
                btn = driver.find_element(By.CSS_SELECTOR, selector)
                btn.click()
                self._random_delay(0.5, 1.0)
                logger.debug("[Leboncoin] Dismissed cookie banner")
                return
            except Exception:
                continue

    @staticmethod
    def _parse_price(raw_text: str) -> Optional[float]:
        """Parse a Leboncoin price string into a float.

        Handles formats like:
        - "29 990 €"
        - "150 €"
        - "1 200,50 €"

        Args:
            raw_text: The raw price text from the page.

        Returns:
            The price as a float, or None if parsing fails.
        """
        cleaned = raw_text.replace("\u00a0", " ").replace("\u202f", " ").strip()
        cleaned = re.sub(r"[€$]", "", cleaned).strip()

        # Leboncoin uses spaces as thousand separators (French convention):
        #   "29 990 €" means 29990 EUR
        #   "1 200,50 €" means 1200.50 EUR
        # The regex captures digits (with optional spaces) and optional decimal part
        match = re.search(r"([\d\s]+(?:,\d{2})?)", cleaned)
        if not match:
            return None

        # Remove thousand-separator spaces, then convert French decimal comma to dot
        price_str = match.group(1).replace(" ", "")

        if "," in price_str:
            price_str = price_str.replace(",", ".")

        try:
            value = float(price_str)
            return value if value > 0 else None
        except ValueError:
            return None

    @staticmethod
    def _extract_price_from_source(page_source: str) -> Optional[float]:
        """Fallback: extract price from page HTML using regex.

        Searches for structured data (JSON-LD) or common price patterns
        embedded in the page source.

        Args:
            page_source: The complete page HTML.

        Returns:
            The first valid price found, or None.
        """
        # Leboncoin embeds pricing data in their React state (JSON).
        # These patterns target the serialized data in the page source.
        patterns = [
            r'"price"\s*:\s*"?(\d+(?:[.,]\d+)?)"?',          # Standard JSON price field
            r'"price_cents"\s*:\s*(\d+)',                      # Price in centimes (divide by 100)
            r'montant.*?(\d[\d\s]*(?:,\d{2})?)\s*[€]',       # French "montant" (amount) pattern
        ]

        for pattern in patterns:
            match = re.search(pattern, page_source)
            if match:
                try:
                    value_str = match.group(1).replace(" ", "").replace(",", ".")
                    value = float(value_str)

                    # Handle price_cents (value in centimes)
                    if "cents" in pattern:
                        value /= 100

                    if value > 0:
                        return value
                except ValueError:
                    continue

        return None
