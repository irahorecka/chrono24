"""
tests/test_exceptions
~~~~~~~~~~~~~~~~~~~~~
"""
import pytest

import chrono24
from chrono24 import session
from chrono24.filters import Filters
from chrono24.exceptions import BotChallengeException, NoListingsFoundException, RequestException
from chrono24.session import get_response
from fake_site import make_response


def test_no_listings_found_exception():
    """Test for NoListingsFoundException."""
    with pytest.raises(NoListingsFoundException):
        chrono24.query("this is an invalid query")


def test_request_exception():
    """Test for RequestException."""
    with pytest.raises(RequestException):
        invalid_url = "https://irahorecka.com/invalid_endpoint"
        # Only attempt 3 requests
        get_response(invalid_url, max_attempts=3)


def test_filters_invalid_key_exception():
    """Test that an invalid filter key raises a ValueError."""
    with pytest.raises(ValueError) as excinfo:
        Filters(to_apply="non_existent_filter").apply()


def test_filters_mixed_invalid_key_exception():
    """Test that a mix of valid and invalid filter keys raises a ValueError."""
    with pytest.raises(ValueError) as excinfo:
        Filters(to_apply=["steel", "invalid_filter_key"]).apply()


def test_filters_none_attribute_error():
    """Test that passing None to Filters causes an AttributeError."""
    with pytest.raises(TypeError):
        filters = Filters(to_apply=None)
        filters.apply()


def test_request_exception_on_invalid_response():
    """Test that RequestException is raised for an invalid HTTP response."""
    with pytest.raises(RequestException):
        invalid_url = "https://chrono24.com/invalid_endpoint"
        get_response(invalid_url, max_attempts=1)  # Reduce attempts for quick failure


def _serve(monkeypatch, status, headers=None):
    """Answer every request with `status` and return the list of requested URLs."""
    calls = []

    def get(url, **kwargs):
        calls.append(url)
        return make_response(url, status=status, headers=headers)

    monkeypatch.setattr(session.requests, "get", get)
    return calls


def test_bot_challenge_is_not_retried(monkeypatch):
    """Test that a Cloudflare challenge raises after a single request."""
    calls = _serve(monkeypatch, 403, {"cf-mitigated": "challenge"})
    with pytest.raises(BotChallengeException):
        get_response("https://chrono24.com/search/index.htm")
    assert len(calls) == 1


@pytest.mark.parametrize("status, attempts", [(403, 1), (404, 1), (429, 3), (503, 3)])
def test_only_transient_errors_are_retried(monkeypatch, status, attempts):
    """Test that only rate limiting and server errors are retried."""
    calls = _serve(monkeypatch, status)
    with pytest.raises(RequestException):
        get_response("https://chrono24.com/search/index.htm", max_attempts=3)
    assert len(calls) == attempts
