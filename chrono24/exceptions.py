"""
chrono24/exceptions
~~~~~~~~~~~~~~~~~~~
"""


class NoListingsFoundException(Exception):
    """No listings were found."""

    pass


class RequestException(Exception):
    """Invalid request or repeated requests failed."""

    pass


class BotChallengeException(RequestException):
    """Request was answered with a Cloudflare challenge instead of the page."""

    pass
