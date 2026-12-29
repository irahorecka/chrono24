"""
chrono24/session
~~~~~~~~~~~~~~~~
"""

import requests as _requests_lib
import tenacity
from bs4 import BeautifulSoup

from chrono24.exceptions import BotChallengeException, RequestException

# Prefer curl_cffi for browser-grade TLS fingerprints; fall back to requests.
try:
    from curl_cffi import requests as _http

    _IMPERSONATE = "chrome"
except ImportError:
    _http = _requests_lib
    _IMPERSONATE = None

# Browser backend — optional, used when Cloudflare challenges appear.
try:
    import selenium  # noqa: F401
    from chrono24.browser import browser_get as _browser_get
except ImportError:
    _browser_get = None

_DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Once a challenge is encountered, all requests go through the browser.
_use_browser = False


def _http_get(url, **kwargs):
    """Perform a low-level HTTP GET request.

    Args:
        url (str): URL to fetch.
        **kwargs: Additional keyword arguments passed to the HTTP client.

    Returns:
        Response: The HTTP response object.
    """
    if _IMPERSONATE:
        return _http.get(url, impersonate=_IMPERSONATE, **kwargs)
    return _http.get(url, **kwargs)


def _make_request(url, **kwargs):
    """Perform a GET request with transparent Cloudflare challenge handling.

    Uses curl_cffi (or requests) for speed. On the first Cloudflare managed
    challenge, switches to a persistent Chrome session for the rest of the
    process lifetime.

    Args:
        url (str): URL to fetch.
        **kwargs: Additional keyword arguments passed to the HTTP client.

    Returns:
        Response: The HTTP response object, or a BrowserResponse if the browser was used.

    Raises:
        BotChallengeException: If a challenge is encountered and no browser backend is available.
    """
    global _use_browser

    # Already challenged before — go straight to the browser.
    if _use_browser:
        if _browser_get is None:
            raise BotChallengeException(
                "Browser backend unavailable. "
                "pip install chrono24[browser]"
            )
        return _browser_get(url)

    headers = kwargs.pop("headers", {})
    if not _IMPERSONATE:
        headers.setdefault("user-agent", _DEFAULT_UA)

    response = _http_get(url, headers=headers, **kwargs)

    if response.headers.get("cf-mitigated") == "challenge":
        if _browser_get is None:
            raise BotChallengeException(
                f"Cloudflare challenge (HTTP {response.status_code}) for {response.url}. "
                "pip install chrono24[browser]"
            )
        print("Cloudflare challenge detected — switching to browser...")
        _use_browser = True
        return _browser_get(url)

    return response


def _is_transient_error(error):
    """Determine whether a failed request is worth retrying.

    Args:
        error (Exception): The exception raised by the request.

    Returns:
        bool: True if the error is transient (429 or 5xx), False otherwise.
    """
    if isinstance(error, _requests_lib.HTTPError):
        status = error.response.status_code
        return status == 429 or status >= 500
    if isinstance(error, (_requests_lib.ConnectionError, _requests_lib.Timeout)):
        return True
    # curl_cffi and other HTTP libraries
    response = getattr(error, "response", None)
    if response is not None:
        status = getattr(response, "status_code", None)
        if status:
            return status == 429 or status >= 500
    name = type(error).__name__
    return "Connection" in name or "Timeout" in name


def _log_retry_attempt(retry_state):
    print(f"Retrying request... Attempt #{retry_state.attempt_number}.")


RETRY_ARGS = {
    "wait": tenacity.wait.wait_random_exponential(multiplier=1, exp_base=2),
    "retry": tenacity.retry_if_exception(_is_transient_error),
    "before_sleep": _log_retry_attempt,
}


def get_html(url, error_message="Failed to execute request.", max_attempts=8):
    """Fetch *url* and return a parsed ``BeautifulSoup`` tree.

    Args:
        url (str): URL to fetch.
        error_message (str): Message printed on failure.
        max_attempts (int): Retry limit for transient errors.

    Returns:
        bs4.BeautifulSoup: Parsed HTML.

    Raises:
        BotChallengeException: Cloudflare challenge could not be solved.
        RequestException: The request failed after retries.
    """
    response = get_response(url, error_message=error_message, max_attempts=max_attempts)
    return BeautifulSoup(response.text, "html.parser")


def get_response(url, error_message="Failed to execute request.", max_attempts=8, **kwargs):
    """Fetch *url* and return the raw response.

    Args:
        url (str): URL to fetch.
        error_message (str): Message printed on failure.
        max_attempts (int): Retry limit for transient errors.

    Returns:
        Response: The HTTP response object.

    Raises:
        BotChallengeException: Cloudflare challenge could not be solved.
        RequestException: The request failed after retries.
    """
    try:
        return _get_tenacity_wrapped_response(url, max_attempts=max_attempts, **kwargs)
    except BotChallengeException:
        raise
    except tenacity.RetryError as e:
        print(error_message)
        cause = e.last_attempt.exception()
        raise RequestException(str(cause)) from cause
    except Exception as e:
        print(error_message)
        raise RequestException(str(e)) from e


def _get_tenacity_wrapped_response(url, max_attempts=8, **kwargs):
    """Retry-wrapped GET request."""
    retry_args = RETRY_ARGS.copy()
    retry_args["stop"] = tenacity.stop.stop_after_attempt(max_attempts)
    for attempt in tenacity.Retrying(**retry_args):
        with attempt:
            response = _make_request(url, **kwargs)
            response.raise_for_status()
            return response
