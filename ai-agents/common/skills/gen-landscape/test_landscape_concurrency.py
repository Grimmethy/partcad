"""Tests for the concurrent tile fetch and the retry in landscape.http. No test touches the network:
urllib.request.urlopen is replaced by a fake everywhere."""

import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import landscape  # noqa: E402


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self.body


class HttpRetryTest(unittest.TestCase):
    def test_fails_once_then_returns_body(self):
        responses = [ConnectionError("reset"), FakeResponse(b"body")]

        def fake(request, timeout=None):
            item = responses.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        with mock.patch("urllib.request.urlopen", side_effect=fake) as urlopen, mock.patch("landscape.time.sleep"):
            self.assertEqual(landscape.http("https://example.invalid/x"), b"body")
        self.assertEqual(urlopen.call_count, 2)

    def test_always_fails_raises_after_four_attempts(self):
        with mock.patch("urllib.request.urlopen", side_effect=ConnectionError("down")) as urlopen, mock.patch(
            "landscape.time.sleep"
        ):
            with self.assertRaises(RuntimeError):
                landscape.http("https://example.invalid/x", what="test")
        self.assertEqual(urlopen.call_count, 4)


class TilePrefetchTest(unittest.TestCase):
    ZOOM = 14
    DELAY = 0.05

    def setUp(self):
        self.cache = tempfile.mkdtemp(prefix="landscape-cache-")
        self.old_cache = os.environ.get("XDG_CACHE_HOME")
        os.environ["XDG_CACHE_HOME"] = self.cache
        self.calls = []

    def tearDown(self):
        if self.old_cache is None:
            os.environ.pop("XDG_CACHE_HOME", None)
        else:
            os.environ["XDG_CACHE_HOME"] = self.old_cache
        shutil.rmtree(self.cache, ignore_errors=True)

    def fake_urlopen(self, request, timeout=None):
        url = request.full_url
        self.calls.append(url)
        time.sleep(self.DELAY)
        return FakeResponse(url.encode())

    def points(self):
        return [(50.0 + 0.02 * i, 10.0 + 0.02 * j) for i in range(6) for j in range(6)]

    def test_prefetch_is_faster_than_sequential_and_files_match_their_urls(self):
        terrarium = landscape.Terrarium(self.ZOOM)
        with mock.patch("urllib.request.urlopen", side_effect=self.fake_urlopen):
            started = time.monotonic()
            terrarium.prefetch(self.points())
            elapsed = time.monotonic() - started

        fetched = len(self.calls)
        self.assertGreaterEqual(fetched, 8, "the test area should need several tiles")
        self.assertEqual(len(set(self.calls)), fetched, "no tile is asked for twice")
        self.assertLess(elapsed, fetched * self.DELAY * 0.6, "prefetch should overlap the requests")

        # Each tile file holds the body of the request for that tile: results go to the right place.
        seen = 0
        for dirpath, _, names in os.walk(os.path.join(landscape.cache_dir(), "terrarium", str(self.ZOOM))):
            for name in names:
                x = os.path.basename(dirpath)
                y = name[: -len(".png")]
                expected = landscape.TERRARIUM.format(z=self.ZOOM, x=x, y=y)
                with open(os.path.join(dirpath, name), "rb") as f:
                    self.assertEqual(f.read(), expected.encode())
                seen += 1
        self.assertEqual(seen, fetched)

    def test_prefetch_skips_tiles_already_on_disk(self):
        terrarium = landscape.Terrarium(self.ZOOM)
        with mock.patch("urllib.request.urlopen", side_effect=self.fake_urlopen):
            terrarium.prefetch(self.points())
            first = len(self.calls)
            terrarium.prefetch(self.points())
        self.assertEqual(len(self.calls), first, "a second prefetch makes no requests")


if __name__ == "__main__":
    unittest.main()
