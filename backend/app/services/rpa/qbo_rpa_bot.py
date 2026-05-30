"""
RPA Fallback Bot for QuickBooks Online
Uses Playwright to automate actions that the QBO API does not support,
such as marking transactions as reconciled in the Banking > For Review tab.

Circuit breaker: activates only after 5+ consecutive QBO API failures in 30 minutes.
"""
import structlog
import json
import time
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass, field

logger = structlog.get_logger()


@dataclass
class CircuitBreakerState:
    """Tracks QBO API failure rate to decide when to fall back to RPA."""
    failure_count: int = 0
    last_failure_at: Optional[datetime] = None
    is_open: bool = False          # True = circuit open, use RPA
    opened_at: Optional[datetime] = None
    FAILURE_THRESHOLD: int = 5
    WINDOW_MINUTES: int = 30
    RESET_MINUTES: int = 60        # Auto-reset after 60 min of no failures

    def record_failure(self):
        now = datetime.utcnow()
        # Reset counter if outside the window
        if self.last_failure_at and (now - self.last_failure_at) > timedelta(minutes=self.WINDOW_MINUTES):
            self.failure_count = 0
        self.failure_count += 1
        self.last_failure_at = now
        if self.failure_count >= self.FAILURE_THRESHOLD and not self.is_open:
            self.is_open = True
            self.opened_at = now
            logger.warning("circuit_breaker_opened",
                           failures=self.failure_count,
                           window_minutes=self.WINDOW_MINUTES)

    def record_success(self):
        self.failure_count = 0
        if self.is_open:
            self.is_open = False
            self.opened_at = None
            logger.info("circuit_breaker_closed")

    def should_use_rpa(self) -> bool:
        if not self.is_open:
            return False
        # Auto-reset after RESET_MINUTES
        if self.opened_at and (datetime.utcnow() - self.opened_at) > timedelta(minutes=self.RESET_MINUTES):
            self.is_open = False
            self.failure_count = 0
            logger.info("circuit_breaker_auto_reset")
            return False
        return True


# Module-level circuit breaker (shared across all bot instances)
_circuit_breaker = CircuitBreakerState()


def get_circuit_breaker() -> CircuitBreakerState:
    return _circuit_breaker


class QBORpaBot:
    """
    Headless browser bot for QBO UI automation.
    Used as a fallback when the QBO API is unavailable or lacks the required endpoint.

    Usage:
        bot = QBORpaBot(username="user@firm.com", password="secret")
        if circuit_breaker.should_use_rpa():
            await bot.match_transactions_in_bank_feed("Chase Checking", txns)
    """

    # QBO selectors — these may need updating if Intuit changes their DOM
    SELECTORS = {
        "email_input": 'input[name="Email"], input[id="ius-userid"]',
        "password_input": 'input[name="Password"], input[id="ius-password"]',
        "sign_in_button": 'button[id="ius-sign-in-submit-btn"], button[data-testid="btn-primary"]',
        "dashboard": "**/app/homepage**",
        "banking_nav": 'a[href*="/app/banking"]',
        "bank_feed_grid": 'div[data-testid="bank-feed-grid"], table.bankFeedTable',
        "for_review_tab": 'button:has-text("For Review"), a:has-text("For Review")',
        "match_button": 'button:has-text("Match"), button[data-testid="match-btn"]',
        "add_button": 'button:has-text("Add"), button[data-testid="add-btn"]',
    }

    def __init__(self, username: str, password: str, cookies_json: str = None):
        self.username = username
        self.password = password
        self.cookies: Optional[List[Dict]] = json.loads(cookies_json) if cookies_json else None
        self._playwright = None
        self._browser = None

    async def _get_page(self):
        """Launch browser and restore session cookies if available."""
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            raise RuntimeError(
                "Playwright is not installed. Run: pip install playwright && playwright install chromium"
            )

        self._playwright = await async_playwright().__aenter__()
        self._browser = await self._playwright.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        context = await self._browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )
        if self.cookies:
            await context.add_cookies(self.cookies)
        page = await context.new_page()
        return page, context

    async def login(self) -> List[Dict]:
        """Log into QBO and save session cookies for reuse."""
        page, context = await self._get_page()
        try:
            logger.info("qbo_rpa_login_start", username=self.username)
            await page.goto("https://qbo.intuit.com/login", wait_until="networkidle", timeout=30000)

            # Fill email
            await page.wait_for_selector(self.SELECTORS["email_input"], timeout=10000)
            await page.fill(self.SELECTORS["email_input"], self.username)
            await page.click(self.SELECTORS["sign_in_button"])

            # Fill password
            await page.wait_for_selector(self.SELECTORS["password_input"], timeout=10000)
            await page.fill(self.SELECTORS["password_input"], self.password)
            await page.click(self.SELECTORS["sign_in_button"])

            # Wait for dashboard
            await page.wait_for_url(self.SELECTORS["dashboard"], timeout=30000)
            logger.info("qbo_rpa_login_success")

            self.cookies = await context.cookies()
            return self.cookies
        finally:
            await self._browser.close()
            await self._playwright.__aexit__(None, None, None)

    async def match_transactions_in_bank_feed(
        self, account_name: str, txns: List[Dict]
    ) -> Dict[str, int]:
        """
        Navigate to Banking > For Review and click 'Match' for each confirmed transaction.

        Each txn dict should have: {'id': str, 'amount': float, 'date': str, 'description': str}
        Returns: {'matched': int, 'failed': int}
        """
        if not self.cookies:
            await self.login()

        page, context = await self._get_page()
        matched = 0
        failed = 0

        try:
            # Navigate to Banking
            await page.goto("https://qbo.intuit.com/app/banking", wait_until="networkidle", timeout=30000)

            # Click "For Review" tab
            try:
                await page.click(self.SELECTORS["for_review_tab"], timeout=5000)
                await page.wait_for_load_state("networkidle", timeout=10000)
            except Exception:
                logger.warning("qbo_rpa_for_review_tab_not_found")

            logger.info("qbo_rpa_navigated_banking", account=account_name, txn_count=len(txns))

            for txn in txns:
                try:
                    # Build a row locator using amount and description
                    amount_str = f"{abs(txn.get('amount', 0)):.2f}"
                    description = txn.get("description", "")[:30]  # truncate for selector safety

                    # Try to find the row by amount
                    row = page.locator(f"tr:has-text('{amount_str}')").first
                    if not await row.is_visible(timeout=3000):
                        logger.warning("qbo_rpa_row_not_found", txn_id=txn.get("id"), amount=amount_str)
                        failed += 1
                        continue

                    # Click the row to expand it
                    await row.click()
                    await page.wait_for_timeout(500)

                    # Try "Match" button first, fall back to "Add"
                    match_btn = row.locator(self.SELECTORS["match_button"]).first
                    if await match_btn.is_visible(timeout=2000):
                        await match_btn.click()
                        await page.wait_for_timeout(800)
                        logger.info("qbo_rpa_matched", txn_id=txn.get("id"), amount=amount_str)
                        matched += 1
                    else:
                        add_btn = row.locator(self.SELECTORS["add_button"]).first
                        if await add_btn.is_visible(timeout=2000):
                            await add_btn.click()
                            await page.wait_for_timeout(800)
                            logger.info("qbo_rpa_added", txn_id=txn.get("id"), amount=amount_str)
                            matched += 1
                        else:
                            logger.warning("qbo_rpa_no_action_button", txn_id=txn.get("id"))
                            failed += 1

                except Exception as e:
                    logger.warning("qbo_rpa_txn_failed", txn_id=txn.get("id"), error=str(e))
                    failed += 1

        except Exception as e:
            logger.error("qbo_rpa_session_failed", error=str(e))
            _circuit_breaker.record_failure()
        else:
            if matched > 0:
                _circuit_breaker.record_success()
        finally:
            await self._browser.close()
            await self._playwright.__aexit__(None, None, None)

        logger.info("qbo_rpa_complete", account=account_name, matched=matched, failed=failed)
        return {"matched": matched, "failed": failed}

    async def scrape_for_review_transactions(self, account_name: str) -> List[Dict]:
        """
        Scrape the 'For Review' tab to get transactions that the QBO API blocks.
        Returns a list of transaction dicts.
        """
        if not self.cookies:
            await self.login()

        page, context = await self._get_page()
        transactions = []

        try:
            await page.goto("https://qbo.intuit.com/app/banking", wait_until="networkidle", timeout=30000)

            try:
                await page.click(self.SELECTORS["for_review_tab"], timeout=5000)
                await page.wait_for_load_state("networkidle", timeout=10000)
            except Exception:
                pass

            # Wait for the grid
            await page.wait_for_selector(self.SELECTORS["bank_feed_grid"], timeout=15000)

            # Extract rows
            rows = await page.query_selector_all("tr[data-testid='bank-feed-row'], tr.bankFeedRow")
            for row in rows:
                try:
                    date_el = await row.query_selector("[data-testid='date'], .date")
                    desc_el = await row.query_selector("[data-testid='description'], .description")
                    amt_el = await row.query_selector("[data-testid='amount'], .amount")

                    date_text = await date_el.inner_text() if date_el else ""
                    desc_text = await desc_el.inner_text() if desc_el else ""
                    amt_text = await amt_el.inner_text() if amt_el else "0"

                    # Parse amount
                    amt_clean = amt_text.replace("$", "").replace(",", "").strip()
                    try:
                        amount = float(amt_clean)
                    except ValueError:
                        amount = 0.0

                    transactions.append({
                        "date": date_text.strip(),
                        "description": desc_text.strip(),
                        "amount": amount,
                        "source": "qbo_rpa_scrape",
                    })
                except Exception:
                    continue

            logger.info("qbo_rpa_scraped", account=account_name, count=len(transactions))
        except Exception as e:
            logger.error("qbo_rpa_scrape_failed", error=str(e))
            _circuit_breaker.record_failure()
        finally:
            await self._browser.close()
            await self._playwright.__aexit__(None, None, None)

        return transactions
