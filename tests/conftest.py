"""
tests/conftest
~~~~~~~~~~~~~~
"""

import pytest
import tenacity

from chrono24 import session
from fake_site import fake_get


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Keep every test off the network and skip retry delays."""
    monkeypatch.setattr(session, "_http_get", fake_get)
    monkeypatch.setattr(session, "_browser_get", None)
    monkeypatch.setattr(session, "_use_browser", False)
    monkeypatch.setitem(session.RETRY_ARGS, "wait", tenacity.wait_none())
