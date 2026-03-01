"""
sahayak.automation.browser
~~~~~~~~~~~~~~~~~~~~~~~~~~
Playwright-based browser automation engine.

Provides a high-level API for navigating government portals, filling
forms, clicking buttons, and capturing screenshots — all in headless
Chromium.

Local dev  → runs Playwright locally.
Production → dispatched to a Fargate task with headless Chromium.
"""

from __future__ import annotations

import asyncio
import base64
import logging
from dataclasses import dataclass, field
from typing import Any, Optional

from playwright.async_api import async_playwright, Browser, Page, BrowserContext

logger = logging.getLogger(__name__)


@dataclass
class FormField:
    """A single field to fill in a web form."""
    selector: str                 # CSS selector or label text
    value: str                    # Value to enter
    field_type: str = "text"      # text | select | checkbox | radio | file
    label: str = ""               # Human-readable name


@dataclass
class AutomationStep:
    """One discrete browser action."""
    action: str                    # navigate | fill | click | select | screenshot | wait | scroll
    selector: str = ""             # CSS selector (for fill/click/select)
    value: str = ""                # URL for navigate, value for fill/select
    description: str = ""          # Human-readable description of this step


@dataclass
class AutomationResult:
    """Outcome of executing an automation plan."""
    success: bool = False
    steps_completed: int = 0
    total_steps: int = 0
    screenshots: list[str] = field(default_factory=list)   # base64 PNGs
    error: Optional[str] = None
    page_title: str = ""
    page_url: str = ""
    extracted_data: dict[str, Any] = field(default_factory=dict)


class BrowserAutomation:
    """
    Manages a headless Chromium session for form-filling automation.

    Usage::

        async with BrowserAutomation() as bot:
            result = await bot.execute(steps)
    """

    def __init__(self, headless: bool = True, slow_mo: int = 300):
        self.headless = headless
        self.slow_mo = slow_mo       # ms between actions (avoids bot detection)
        self._playwright = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None

    async def __aenter__(self):
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=self.headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ],
        )
        self._context = await self._browser.new_context(
            viewport={"width": 1280, "height": 800},
            locale="en-IN",
            timezone_id="Asia/Kolkata",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )
        self._page = await self._context.new_page()
        return self

    async def __aexit__(self, *exc):
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    # ── Core actions ──────────────────────────────────────────────────

    async def navigate(self, url: str, wait_until: str = "domcontentloaded"):
        """Navigate to a URL and wait for the page to load."""
        logger.info("Navigating to %s", url)
        await self._page.goto(url, wait_until=wait_until, timeout=30_000)

    async def fill_field(self, selector: str, value: str):
        """Fill a text/textarea field."""
        logger.info("Filling '%s' → %s", selector, value[:40])
        # Try CSS selector first, then fall back to label/placeholder text
        try:
            el = self._page.locator(selector).first
            await el.wait_for(state="visible", timeout=5_000)
            await el.click()
            await el.fill(value)
        except Exception:
            # Fallback: try matching by placeholder or label text
            el = self._page.get_by_placeholder(selector).or_(
                self._page.get_by_label(selector)
            ).first
            await el.fill(value)

    async def select_option(self, selector: str, value: str):
        """Select an option from a <select> dropdown."""
        logger.info("Selecting '%s' in %s", value, selector)
        try:
            await self._page.select_option(selector, value=value, timeout=5_000)
        except Exception:
            # Try by label text
            await self._page.select_option(selector, label=value, timeout=5_000)

    async def click(self, selector: str):
        """Click a button or link."""
        logger.info("Clicking '%s'", selector)
        try:
            el = self._page.locator(selector).first
            await el.wait_for(state="visible", timeout=5_000)
            await el.click()
        except Exception:
            # Fallback: try by text content
            await self._page.get_by_text(selector).first.click()

    async def wait(self, ms: int = 2000):
        """Wait for a specified duration (e.g. after form submit)."""
        await self._page.wait_for_timeout(ms)

    async def scroll_down(self):
        """Scroll to the bottom of the page."""
        await self._page.evaluate("window.scrollTo(0, document.body.scrollHeight)")

    async def take_screenshot(self) -> str:
        """Capture a screenshot and return as base64 PNG."""
        raw = await self._page.screenshot(full_page=False)
        return base64.b64encode(raw).decode("ascii")

    async def get_page_info(self) -> dict:
        """Return current page title and URL."""
        return {
            "title": await self._page.title(),
            "url": self._page.url,
        }

    async def extract_text(self, selector: str = "body") -> str:
        """Extract visible text from an element."""
        el = self._page.locator(selector).first
        return await el.inner_text()

    # ── Execute a full automation plan ─────────────────────────────────

    async def execute(self, steps: list[AutomationStep]) -> AutomationResult:
        """
        Run a sequence of automation steps and return the result.
        Takes a screenshot after each major action.
        """
        result = AutomationResult(total_steps=len(steps))

        for i, step in enumerate(steps):
            try:
                logger.info(
                    "Step %d/%d: %s — %s",
                    i + 1, len(steps), step.action, step.description,
                )

                if step.action == "navigate":
                    await self.navigate(step.value)

                elif step.action == "fill":
                    await self.fill_field(step.selector, step.value)

                elif step.action == "select":
                    await self.select_option(step.selector, step.value)

                elif step.action == "click":
                    await self.click(step.selector)

                elif step.action == "wait":
                    await self.wait(int(step.value) if step.value else 2000)

                elif step.action == "scroll":
                    await self.scroll_down()

                elif step.action == "screenshot":
                    pass  # screenshot taken below

                else:
                    logger.warning("Unknown action: %s", step.action)

                # Capture state after each step
                result.steps_completed = i + 1

                # Screenshot after navigations and form submits
                if step.action in ("navigate", "click", "screenshot"):
                    screenshot = await self.take_screenshot()
                    result.screenshots.append(screenshot)

            except Exception as exc:
                logger.error("Step %d failed: %s", i + 1, exc)
                result.error = f"Step {i + 1} ({step.action}): {str(exc)}"
                # Take error screenshot
                try:
                    result.screenshots.append(await self.take_screenshot())
                except Exception:
                    pass
                break

        # Final page state
        info = await self.get_page_info()
        result.page_title = info["title"]
        result.page_url = info["url"]
        result.success = result.steps_completed == result.total_steps

        return result


def run_automation(steps: list[AutomationStep], headless: bool = True) -> AutomationResult:
    """
    Synchronous wrapper — call from a regular (non-async) LangGraph node.
    Spins up an event loop, runs the automation, returns the result.
    """
    async def _run():
        async with BrowserAutomation(headless=headless) as bot:
            return await bot.execute(steps)

    # Use a fresh event loop so this works from sync context
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # We're inside an async context (e.g. FastAPI) — use a thread
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                return pool.submit(lambda: asyncio.run(_run())).result(timeout=120)
        else:
            return loop.run_until_complete(_run())
    except RuntimeError:
        return asyncio.run(_run())
