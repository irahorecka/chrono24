"""
chrono24/session
~~~~~~~~~~~~~~~~
"""

import requests
import tenacity
from bs4 import BeautifulSoup
from faker import Faker

from chrono24.exceptions import BotChallengeException, RequestException


def _log_retry_attempt(retry_state):
    """Logs retry state to console if request retry failed.

    Args:
        retry_state (tenacity.retry): Retry object.
    """
    print(f"Retrying request... Attempt #{retry_state.attempt_number}.")


def _is_transient_error(error):
    """Whether a failed request is worth retrying.

    Args:
        error (BaseException): Exception raised by the request.

    Returns:
        bool: True for connection errors, timeouts, rate limiting (429), and server errors (5xx).
    """
    if isinstance(error, requests.HTTPError):
        status = error.response.status_code
        return status == 429 or status >= 500
    return isinstance(error, (requests.ConnectionError, requests.Timeout))


RETRY_ARGS = {
    "wait": tenacity.wait.wait_random_exponential(multiplier=1, exp_base=2),
    "retry": tenacity.retry_if_exception(_is_transient_error),
    "before_sleep": _log_retry_attempt,
}


def get_html(url, error_message="Failed to execute request.", max_attempts=8):
    """Takes URL and converts to `bs4.BeautifulSoup` object. Retries requests for `max_attempts` if request fails;
    if request still fails thereafter, None is returned.

    Args:
        url (str): URL to query and convert to `bs4.BeautifulSoup` object.
        error_message (str, optional): Error message to print if requests failed. Defaults to "Failed to
            execute request."
        max_attempts (int, optional): Maximum number of re-attempts prior to forfeiting request. Defaults
            to 8.

    Returns:
        bs4.BeautifulSoup: `bs4.BeautifulSoup` object if requested response was successful.

    Raises:
        BotChallengeException: The request was answered with a Cloudflare challenge.
        RequestException: The request failed.
    """
    response = get_response(url, error_message=error_message, max_attempts=max_attempts)
    return BeautifulSoup(response.text, "html.parser")


def get_response(*args, error_message="Failed to execute request.", max_attempts=8, **kwargs):
    """Makes get request using the tenacity wrapper to retry failed requests. Returns response object if
    request is successful; returns None if request failed after max retries.

    Args:
        *args (Any): Positional arguments to pass to `requests.Session().get`.
        error_message (str, optional): Error message to print if requests failed. Defaults to "Failed to
            execute request."
        max_attempts (int, optional): Maximum number of re-attempts prior to forfeiting request. Defaults
            to 8.
        **kwargs (Any): Keyword arguments to pass to `requests.Session().get`.

    Returns:
        requests.models.Response: Returns response if request was successful.

    Raises:
        BotChallengeException: The request was answered with a Cloudflare challenge.
        RequestException: The request failed.
    """
    try:
        return _get_tenacity_wrapped_response(*args, max_attempts=max_attempts, **kwargs)
    except tenacity.RetryError as e:
        print(error_message)
        cause = e.last_attempt.exception()
        raise RequestException(str(cause)) from cause
    except requests.RequestException as e:
        print(error_message)
        raise RequestException(str(e)) from e


def _get_tenacity_wrapped_response(*args, max_attempts=8, **kwargs):
    """Makes tenacity-wrapped get request and retries request if it fails.

    Args:
        *args (Any): Positional arguments to pass to `requests.Session().get`.
        max_attempts (int): Maximum number of re-attempts prior to forfeiting request. Defaults to 8.
        **kwargs (Any): Keyword arguments to pass to `requests.Session().get`.

    Returns:
        requests.models.Response : Returns response and session object if request was successful.

    Raises:
        tenacity.RetryError: Failed to get request after max retries.
        requests.exceptions.HTTPError: A non-transient HTTP error occurred.
        BotChallengeException: The request was answered with a Cloudflare challenge.
    """
    retry_args = RETRY_ARGS.copy()
    retry_args["stop"] = tenacity.stop.stop_after_attempt(max_attempts)
    for attempt in tenacity.Retrying(**retry_args):
        with attempt:
            response = requests.get(
                *args,
                **kwargs,
                headers={**_generate_dom_specific_header(), **kwargs.get("headers", {})},
            )
            if response.headers.get("cf-mitigated") == "challenge":
                raise BotChallengeException(
                    f"Cloudflare challenge (HTTP {response.status_code}) for {response.url}"
                )
            response.raise_for_status()
            return response


def _generate_dom_specific_header():
    """Generates a simplified DOM-specific HTTP header using the Faker library.

    Returns:
        dict: A dictionary containing dynamically generated HTTP headers.
    """
    # Initialize Faker
    faker = Faker()
    # Static headers with dynamic tweaks for slight variations
    headers = {
        "accept": "*/*",
        "accept-encoding": "gzip, deflate",
        "accept-language": faker.random_element(
            elements=["pt-PT,pt;q=0.9,en-US;q=0.8,en;q=0.7", "en-US,en;q=0.9,fr-FR;q=0.8,fr;q=0.7"]
        ),
        "cookie": f"uid={faker.uuid4()}",  # Dynamic UID for each session
        "referer": faker.url(),  # Dynamic referer URL
        "sec-ch-ua": f'" Not A;Brand";v="99", "Chromium";v="{faker.random_int(90, 100)}", "Google Chrome";v="{faker.random_int(90, 100)}"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": f'"{faker.random_element(elements=["Windows", "Linux", "macOS"])}"',  # Randomize platform
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
        "user-agent": faker.user_agent(),  # Generate a realistic User-Agent string
    }
    # Optional: Add minor headers to further mimic real requests
    headers["X-Requested-With"] = faker.random_element(elements=["XMLHttpRequest", "Fetch"])
    headers["Pragma"] = "no-cache"  # Prevents caching
    return headers
