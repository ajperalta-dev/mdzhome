import unittest

from scripts.validate_sources import Links, SOURCES, probe_source


class SourceValidationTests(unittest.TestCase):
    def test_missing_robots_allows_bounded_spot_check(self):
        calls = []

        def fetch(url):
            calls.append(url)
            if url.endswith("robots.txt"):
                return 404, b"", "http_404"
            if "propiedades.php" in url:
                return 200, b'<a class="property-card" href="ficha.php?prp_id=507&amp;usr_id=115744">Casa</a>', None
            return 200, b'<h1>ID: 115744-507</h1>', None

        result = probe_source("rem", SOURCES["rem"], fetch, lambda _: None)
        self.assertEqual(result["status"], "accessible_spot_check")
        self.assertEqual(result["coverage"], "spot_check_only")
        self.assertEqual(len(calls), 3)
        self.assertEqual(result["checks"][1]["property_links"], 1)

    def test_robots_network_failure_stops_before_listing(self):
        calls = []

        def fetch(url):
            calls.append(url)
            return None, b"", "network_error"

        result = probe_source("rem", SOURCES["rem"], fetch, lambda _: None)
        self.assertEqual(result["status"], "robots_unavailable")
        self.assertEqual(len(calls), 1)

    def test_restrictions_require_review_without_further_requests(self):
        result = probe_source("calle", SOURCES["calle"],
                              lambda _: (200, b"User-agent: *\nDisallow: /privado", None), lambda _: None)
        self.assertEqual(result["status"], "robots_review_required")
        self.assertEqual(len(result["checks"]), 1)

    def test_forbidden_stops_without_retrying_or_fetching_detail(self):
        calls = []

        def fetch(url):
            calls.append(url)
            return (404, b"", "http_404") if url.endswith("robots.txt") else (403, b"", "http_403")

        result = probe_source("rem", SOURCES["rem"], fetch, lambda _: None)
        self.assertEqual(result["status"], "blocked_or_rate_limited")
        self.assertEqual(len(calls), 2)

    def test_http_200_challenge_is_not_success(self):
        def fetch(url):
            return (404, b"", "http_404") if url.endswith("robots.txt") else (200, b"<h1>Verify you are human</h1>", None)

        result = probe_source("rem", SOURCES["rem"], fetch, lambda _: None)
        self.assertEqual(result["status"], "failed_spot_check")
        self.assertEqual(result["checks"][1]["error"], "unexpected_html_or_empty_listing")

    def test_links_unescape_and_deduplicate(self):
        parser = Links()
        parser.feed('<a href="ficha.php?prp_id=1&amp;usr_id=2">A</a><a href="ficha.php?prp_id=1&amp;usr_id=2">B</a>')
        self.assertEqual(parser.hrefs, {"ficha.php?prp_id=1&usr_id=2"})


if __name__ == "__main__":
    unittest.main()
