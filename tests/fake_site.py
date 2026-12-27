"""
tests/fake_site
~~~~~~~~~~~~~~~
Offline stand-in for Chrono24. The HTML is synthetic: it holds only what the parser reads, so it
cannot tell you whether the parser still matches the live site.
"""

from urllib.parse import parse_qs, urlsplit

import requests

TOTAL_LISTINGS = 200
PAGE_SIZE = 60  # The live site returns this many, whatever `pageSize` asks for
NO_RESULT_QUERIES = {"this is an invalid query", "NonExistentModel12345"}

LISTING = """
<div class="js-listing-item-container">
  <img data-lazy-sweet-spot-master-src="https://img.example/{number}-Square_SIZE_.jpg">
  <div class="listing-item-image-badge-wrapper">Popular</div>
  <a class="js-listing-item-link" href="/rolex/datejust--id{number}.htm">
    <p class="text-bold text-ellipsis">Rolex Datejust</p>
    <p class="text-ellipsis">36mm steel</p>
  </a>
  <p class="wt-listing-item-price"><strong>$5,000</strong></p>
  <p class="text-sm text-muted">+ $100 for shipping</p>
  <button class="wt-listing-item-location" data-content="This dealer is from Canada."></button>
</div>
"""

DETAIL = """
<table><tbody>
  <tr><th>Brand</th><td>Rolex</td></tr>
  <tr><th>Condition</th><td><button>Very good</button>
    <p>Minor signs of wear.</p></td></tr>
</tbody></table>
<table><tbody><tr><td>Description</td></tr><tr><td>A steel Datejust.</td></tr></tbody></table>
<span class="payment-icon payment-icon-visa"></span>
<span class="js-shipping-time">Anticipated delivery: Jan 5 - Jan 8</span>
<button class="js-link-merchant-name">Example Dealer</button>
<span class="rating">4.8</span>
<button class="js-link-merchant-reviews">10 reviews</button>
<button class="dealer-bonus-badge" data-content="&lt;span class=''&gt;Trusted&lt;/span&gt;"></button>
"""


def make_response(url, status=200, body="", headers=None):
    """Build a real `requests.Response` without touching the network."""
    response = requests.Response()
    response.url = url
    response.status_code = status
    response.headers.update(headers or {})
    response.encoding = "utf-8"
    response._content = body.encode("utf-8")
    return response


def fake_get(url, **kwargs):
    """Replacement for `requests.get` that serves search and listing pages."""
    parts = urlsplit(url)
    if "--id" in parts.path:
        return make_response(url, body=DETAIL)
    if not parts.path.startswith("/search/"):
        return make_response(url, status=404)

    params = parse_qs(parts.query)
    query = params.get("query", [""])[0]
    total = 0 if query in NO_RESULT_QUERIES else TOTAL_LISTINGS
    page = int(params.get("showPage", [1])[0])
    numbers = range((page - 1) * PAGE_SIZE, min(page * PAGE_SIZE, total))
    body = (
        f"<strong>{total:,} listings</strong>"
        f"<div id='wt-watches'>{''.join(LISTING.format(number=n) for n in numbers)}</div>"
    )
    return make_response(url, body=body)
