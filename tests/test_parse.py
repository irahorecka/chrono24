"""
tests/test_parse
~~~~~~~~~~~~~~~~
"""

import pytest

import chrono24
from chrono24.exceptions import NoListingsFoundException
from fake_site import DETAIL, LISTING, fake_get


def test_parse_listings():
    """Test parsing a search results page without a query."""
    page = fake_get("https://chrono24.com/search/index.htm?query=Rolex").content
    listings = chrono24.parse_listings(page)
    assert len(listings) == 60
    assert listings[0]["url"] == "https://chrono24.com/rolex/datejust--id0.htm"


def test_parse_listing_fields():
    """Test every field read from a search result."""
    page = f"<div id='wt-watches'>{LISTING.format(number=7)}</div>"
    assert chrono24.parse_listings(page) == [
        {
            "id": "7",
            "url": "https://chrono24.com/rolex/datejust--id7.htm",
            "manufacturer": "Rolex",
            "certification_status": "null",
            "title": "Rolex Datejust",
            "description": "36mm steel",
            "price": "$5,000",
            "shipping_price": "$100",
            "location": "Canada",
            "merchant_name": "Dealer",
            "badge": "Popular",
            "image_urls": ["https://img.example/7-ExtraLarge.jpg"],
        }
    ]


def test_parse_certified_listing_from_two_word_manufacturer():
    """Test the certified badge and a manufacturer whose name has a space."""
    listing = (
        LISTING.format(number=1)
        .replace("/rolex/", "/patekphilippe/")
        .replace("Rolex Datejust", "Patek Philippe Gondolo")
        .replace("<img", '<div class="certified-badge"></div><img')
    )
    parsed = chrono24.parse_listings(f"<div id='wt-watches'>{listing}</div>")[0]
    assert parsed["manufacturer"] == "Patek Philippe"
    assert parsed["certification_status"] == "certified"


def test_parse_listings_with_absolute_links():
    """Test that links a browser rewrote to absolute URLs are left intact."""
    listing = LISTING.format(number=1).replace('href="/', 'href="https://www.chrono24.com/')
    listings = chrono24.parse_listings(f"<div id='wt-watches'>{listing}</div>")
    assert listings[0]["url"] == "https://www.chrono24.com/rolex/datejust--id1.htm"


@pytest.mark.parametrize("page", ["<title>Just a moment...</title>", "<div id='wt-watches'></div>"])
def test_parse_listings_without_listings(page):
    """Test that a page with no listings raises instead of returning nothing."""
    with pytest.raises(NoListingsFoundException):
        chrono24.parse_listings(page)


def test_parse_listing_details():
    """Test parsing a single listing's page."""
    details = chrono24.parse_listing_details(DETAIL)
    assert details["brand"] == "Rolex"
    assert details["condition"] == "Very good Minor signs of wear."
    assert details["description"] == "A steel Datejust."
    assert details["availabe_payments"] == ["visa"]
    assert details["merchant_name"] == "Example Dealer"


def test_parse_listing_details_of_wrong_page():
    """Test that a page without listing details raises."""
    with pytest.raises(NoListingsFoundException):
        chrono24.parse_listing_details("<title>Just a moment...</title>")
