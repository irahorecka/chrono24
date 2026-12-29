"""
chrono24/browser
~~~~~~~~~~~~~~~~
"""

import atexit
import time


# CDP scripts injected before every page load to mask automation signals.
_STEALTH_SCRIPTS = [
    'Object.defineProperty(navigator, "webdriver", {get: () => undefined})',
    """Object.defineProperty(navigator, 'plugins', {
        get: () => [
            {name: 'Chrome PDF Plugin', filename: 'internal-pdf-viewer'},
            {name: 'Chrome PDF Viewer', filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai'},
            {name: 'Native Client', filename: 'internal-nacl-plugin'},
        ],
    })""",
    """Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']})""",
    """window.chrome = {
        runtime: {
            onMessage: { addListener: function(){}, removeListener: function(){} },
            sendMessage: function(){},
        },
    }""",
    """const originalQuery = window.navigator.permissions.query;
    window.navigator.permissions.query = (parameters) =>
        parameters.name === 'notifications'
            ? Promise.resolve({ state: Notification.permission })
            : originalQuery(parameters)""",
    """Object.defineProperty(navigator, 'hardwareConcurrency', {get: () => 8})""",
    """Object.defineProperty(navigator, 'deviceMemory', {get: () => 8})""",
]

_CF_CHALLENGE_TITLE = "Just a moment..."

# Persistent browser session — launched once, reused for all requests.
_driver = None
_headless_failed = False  # Once headless fails, go straight to headful.


def _cleanup():
    global _driver
    if _driver is not None:
        try:
            _driver.quit()
        except Exception:
            pass
        _driver = None


atexit.register(_cleanup)


def launch_driver(headless=True):
    """Create a Chrome WebDriver with stealth patches.

    Tries ``undetected-chromedriver`` first, then falls back to stock Selenium
    with CDP-based stealth scripts.

    Args:
        headless (bool): Whether to run Chrome in headless mode. Defaults to True.

    Returns:
        WebDriver: A configured Chrome WebDriver instance.
    """
    try:
        import undetected_chromedriver as uc

        options = uc.ChromeOptions()
        if headless:
            options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        return uc.Chrome(options=options)
    except ImportError:
        pass

    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    options = Options()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    driver = webdriver.Chrome(options=options)

    for script in _STEALTH_SCRIPTS:
        driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": script})

    ua = driver.execute_cdp_cmd("Browser.getVersion", {}).get("userAgent", "")
    if "HeadlessChrome" in ua:
        driver.execute_cdp_cmd(
            "Network.setUserAgentOverride",
            {"userAgent": ua.replace("HeadlessChrome", "Chrome")},
        )

    return driver


def _get_driver():
    """Return the persistent driver, launching one if needed.

    Returns:
        WebDriver: The active Chrome WebDriver instance.
    """
    global _driver
    if _driver is not None:
        # Verify the existing session is still alive.
        try:
            _driver.title  # noqa — side-effect check
            return _driver
        except Exception:
            _driver = None

    _driver = launch_driver(headless=not _headless_failed)
    return _driver


def _wait_for_page(driver, timeout=90):
    """Wait until the Cloudflare challenge clears and the page loads.

    Args:
        driver (WebDriver): The Chrome WebDriver instance.
        timeout (int): Seconds to wait before giving up. Defaults to 90.

    Returns:
        bool: True if the page loaded successfully, False on timeout.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            title = driver.title or ""
            ready = driver.execute_script("return document.readyState")
        except Exception:
            time.sleep(1)
            continue
        if title and title != _CF_CHALLENGE_TITLE and ready == "complete":
            return True
        time.sleep(1)
    return False


def browser_get(url, timeout=90):
    """Fetch *url* through the persistent browser session.

    If a Cloudflare challenge appears, the browser solves it in-page before
    returning. The browser session persists cookies, so subsequent requests on
    the same domain skip the challenge.

    Args:
        url (str): URL to fetch.
        timeout (int): Seconds to wait for the challenge to clear.

    Returns:
        BrowserResponse: A response-like object with ``.text``, ``.url``,
        ``.status_code``, ``.headers``, and ``.raise_for_status()``.
    """
    global _driver, _headless_failed

    driver = _get_driver()
    driver.get(url)
    solved = _wait_for_page(driver, timeout)

    if not solved and not _headless_failed:
        # Headless didn't pass — retry headful.
        _headless_failed = True
        try:
            _driver.quit()
        except Exception:
            pass
        print("Headless Chrome could not solve the challenge — retrying with a visible browser...")
        _driver = launch_driver(headless=False)
        driver = _driver
        driver.get(url)
        solved = _wait_for_page(driver, timeout)

    # Give SPA content a moment to render after the page reports "complete".
    if solved:
        time.sleep(2)

    return BrowserResponse(
        text=driver.page_source,
        url=driver.current_url,
        ok=solved,
    )


class BrowserResponse:
    """A minimal response object that mimics ``requests.Response``."""

    def __init__(self, text, url, ok=True):
        """Initialize a BrowserResponse with page source from the browser.

        Args:
            text (str): The page source HTML.
            url (str): The final URL after any redirects.
            ok (bool): Whether the page loaded successfully. Defaults to True.
        """
        self.text = text
        self.url = url
        self.status_code = 200 if ok else 403
        self.headers = {}
        self.encoding = "utf-8"

    def raise_for_status(self):
        """Raise an exception if the response status indicates failure.

        Raises:
            Exception: If the status code is 400 or above.
        """
        if self.status_code >= 400:
            raise Exception(f"HTTP {self.status_code} for {self.url}")
