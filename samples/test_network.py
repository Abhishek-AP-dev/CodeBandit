"""A pytest file that proves the sandbox has no network. Upload it with "Run dynamic tests" ticked."""

import urllib.request


def test_can_reach_the_internet():
    """Passes on a normal computer with internet; fails in the sandbox because --network none blocks it."""
    urllib.request.urlopen("https://example.com", timeout=5)
