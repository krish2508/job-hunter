"""LinkedIn browser session handling (docs/SCRAPER.md §1–2).

Uses a persistent Chromium profile (`user_data_dir`) so the full authenticated fingerprint
(cookies, local storage) is reused across runs — more natural-looking than re-injecting cookies,
and it means we never store credentials ourselves. Login is a one-time interactive step.
"""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import BrowserContext, Playwright

from jobhunt.core.config import PROJECT_ROOT
from jobhunt.core.logging import get_logger

log = get_logger("jobhunt.linkedin.session")

SESSION_DIR = PROJECT_ROOT / ".session" / "linkedin"

# Two separate accounts → two separate persistent profiles. `scrape` is a throwaway account used
# only for browsing/searching (where the bot-detection risk lives); `apply` is the real account,
# used only to submit applications. Keeping them apart means a scrape-side ban never touches the
# account you actually apply from. `scrape` reuses the original profile dir for backward compat.
ACCOUNTS = ("scrape", "apply")
DEFAULT_ACCOUNT = "scrape"
_PROFILE_DIRS = {
    "scrape": SESSION_DIR / "profile",
    "apply": SESSION_DIR / "profile-apply",
}

LOGIN_URL = "https://www.linkedin.com/login"
FEED_URL = "https://www.linkedin.com/feed/"

_LAUNCH_ARGS = ["--disable-blink-features=AutomationControlled"]


def profile_dir(account: str = DEFAULT_ACCOUNT) -> Path:
    if account not in _PROFILE_DIRS:
        raise ValueError(f"unknown account {account!r}; expected one of {ACCOUNTS}")
    return _PROFILE_DIRS[account]


def launch_context(
    p: Playwright, *, headful: bool, account: str = DEFAULT_ACCOUNT
) -> BrowserContext:
    """Open a persistent context bound to the given account's saved LinkedIn profile."""
    pdir = profile_dir(account)
    pdir.mkdir(parents=True, exist_ok=True)
    return p.chromium.launch_persistent_context(
        str(pdir),
        headless=not headful,
        args=_LAUNCH_ARGS,
        viewport={"width": 1366, "height": 900},
    )


def is_authenticated(context: BrowserContext) -> bool:
    """Best-effort check: load the feed and see if we stay (vs redirect to login/authwall)."""
    page = context.pages[0] if context.pages else context.new_page()
    page.goto(FEED_URL, wait_until="domcontentloaded")
    url = page.url
    return "/login" not in url and "/authwall" not in url and "/checkpoint" not in url


def login(account: str = DEFAULT_ACCOUNT, timeout_ms: int = 180_000) -> bool:
    """Interactive one-time login for one account. Opens a real browser; you log in by hand
    (incl. 2FA). Use the throwaway account for `scrape` and your real account for `apply`.

    Returns True once an authenticated feed is reached. Credentials are never read by the app.
    """
    from playwright.sync_api import sync_playwright

    pdir = profile_dir(account)
    with sync_playwright() as p:
        context = launch_context(p, headful=True, account=account)
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(LOGIN_URL, wait_until="domcontentloaded")
        log.info("Complete the LinkedIn login for the %s account in the opened window…", account)
        try:
            page.wait_for_url("**/feed/**", timeout=timeout_ms)
            ok = True
            log.info("Login detected; %s session saved to %s", account, pdir)
        except Exception:  # noqa: BLE001 - timeout or navigation issue
            ok = is_authenticated(context)
            log.warning("Did not detect feed navigation; authenticated=%s", ok)
        context.close()
        return ok
