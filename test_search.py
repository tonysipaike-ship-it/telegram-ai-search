import unittest
from unittest.mock import Mock, patch

import requests

from search import (
    SearchResult,
    build_queries,
    build_query,
    format_results,
    merge_results,
    parse_results,
    search_web,
)

SAMPLE_HTML = """
<html><body>
  <div class="result">
    <h2 class="result__title">
      <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Ft.me%2Fexample&amp;rut=abc">Example Channel</a>
    </h2>
    <a class="result__snippet">A useful <b>Telegram</b> channel.</a>
  </div>
  <div class="result">
    <h2 class="result__title">
      <a class="result__a" href="https://example.com/page">Example Page</a>
    </h2>
  </div>
  <div class="result">
    <h2 class="result__title">
      <a class="result__a" href="https://example.com/page">Duplicate</a>
    </h2>
  </div>
  <div class="result"><p>No link here</p></div>
</body></html>
"""


class ParseResultsTest(unittest.TestCase):
    def test_unwraps_duckduckgo_redirect(self):
        results = parse_results(SAMPLE_HTML)
        self.assertEqual(results[0].url, "https://t.me/example")
        self.assertEqual(results[0].title, "Example Channel")
        self.assertEqual(results[0].snippet, "A useful Telegram channel.")

    def test_deduplicates_and_skips_linkless_results(self):
        results = parse_results(SAMPLE_HTML)
        self.assertEqual([r.url for r in results],
                         ["https://t.me/example", "https://example.com/page"])

    def test_respects_limit(self):
        self.assertEqual(len(parse_results(SAMPLE_HTML, limit=1)), 1)

    def test_empty_html(self):
        self.assertEqual(parse_results("<html></html>"), [])


class SearchWebTest(unittest.TestCase):
    @patch("search.requests.get")
    def test_http_error_propagates(self, mock_get):
        mock_get.return_value = Mock(
            status_code=503,
            raise_for_status=Mock(side_effect=requests.HTTPError("503")),
        )
        with self.assertRaises(requests.HTTPError):
            search_web("news")

    @patch("search.requests.get")
    def test_telegram_mode_searches_tme_first(self, mock_get):
        mock_get.return_value = Mock(text=SAMPLE_HTML, raise_for_status=Mock())
        results = search_web("news", mode="telegram")
        # Same page from both sources de-duplicates to 2 results.
        self.assertEqual(len(results), 2)
        queries = [c.kwargs["params"]["q"] for c in mock_get.call_args_list]
        self.assertEqual(queries, ["news site:t.me", "news Telegram"])

    @patch("search.requests.get")
    def test_all_mode_merges_sources_and_ranks_tme_first(self, mock_get):
        web_html = SAMPLE_HTML.replace("https%3A%2F%2Ft.me%2Fexample", "https%3A%2F%2Fnews.example%2Fx")
        mock_get.side_effect = [
            Mock(text=SAMPLE_HTML, raise_for_status=Mock()),
            Mock(text=SAMPLE_HTML, raise_for_status=Mock()),
            Mock(text=web_html, raise_for_status=Mock()),
        ]
        results = search_web("news", mode="all")
        self.assertEqual(results[0].url, "https://t.me/example")
        self.assertIn("https://news.example/x", [r.url for r in results])
        self.assertEqual(mock_get.call_count, 3)

    @patch("search.requests.get")
    def test_one_source_failing_still_returns_results(self, mock_get):
        mock_get.side_effect = [
            requests.ConnectionError("down"),
            Mock(text=SAMPLE_HTML, raise_for_status=Mock()),
        ]
        results = search_web("news", mode="telegram")
        self.assertEqual(len(results), 2)

    @patch("search.requests.get")
    def test_web_mode_searches_query_as_is(self, mock_get):
        mock_get.return_value = Mock(text=SAMPLE_HTML, raise_for_status=Mock())
        search_web("曼联 新闻", mode="web")
        _, kwargs = mock_get.call_args
        self.assertEqual(kwargs["params"], {"q": "曼联 新闻"})


class BuildQueryTest(unittest.TestCase):
    def test_modes(self):
        self.assertEqual(build_queries("news", "telegram"),
                         ["news site:t.me", "news Telegram"])
        self.assertEqual(build_queries("news", "web"), ["news"])
        self.assertEqual(build_queries("news", "all"),
                         ["news site:t.me", "news Telegram", "news"])
        self.assertEqual(build_query("news", "web"), "news")

    def test_unknown_mode_rejected(self):
        with self.assertRaises(ValueError):
            build_queries("news", "images")


class MergeResultsTest(unittest.TestCase):
    def test_dedup_and_tme_first(self):
        a = SearchResult(title="Web", url="https://example.com")
        b = SearchResult(title="TG", url="https://t.me/chan")
        merged = merge_results([[a, b], [a]], limit=8)
        self.assertEqual([r.url for r in merged],
                         ["https://t.me/chan", "https://example.com"])


class FormatResultsTest(unittest.TestCase):
    def test_drops_whole_entries_instead_of_cutting_links(self):
        results = [
            SearchResult(title="A", url="https://a.example"),
            SearchResult(title="B" * 100, url="https://b.example"),
        ]
        text = format_results(results, max_length=50)
        self.assertIn("https://a.example", text)
        self.assertNotIn("b.example", text)


if __name__ == "__main__":
    unittest.main()
