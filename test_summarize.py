import os
import unittest
from unittest.mock import Mock, patch

import requests

from search import SearchResult
from summarize import (
    SummarizeError,
    ai_configured,
    build_prompt,
    format_summary,
    summarize_results,
)

RESULTS = [
    SearchResult(title="Channel A", url="https://t.me/a", snippet="About A"),
    SearchResult(title="Page B", url="https://example.com/b"),
]


class BuildPromptTest(unittest.TestCase):
    def test_includes_query_and_numbered_results(self):
        prompt = build_prompt("news", RESULTS)
        self.assertIn("news", prompt)
        self.assertIn("1. Channel A", prompt)
        self.assertIn("https://t.me/a", prompt)
        self.assertIn("不要编造", prompt)


class SummarizeResultsTest(unittest.TestCase):
    def test_requires_api_key(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(ai_configured())
            with self.assertRaises(SummarizeError):
                summarize_results("news", RESULTS)

    @patch("summarize.requests.post")
    def test_returns_summary_and_uses_env_config(self, mock_post):
        mock_post.return_value = Mock(
            raise_for_status=Mock(),
            json=Mock(return_value={
                "choices": [{"message": {"content": "  这是总结。  "}}]
            }),
        )
        env = {
            "AI_API_KEY": "test-key",
            "AI_BASE_URL": "https://api.example.com/v1/",
            "AI_MODEL": "some-model",
        }
        with patch.dict(os.environ, env, clear=True):
            self.assertTrue(ai_configured())
            self.assertEqual(summarize_results("news", RESULTS), "这是总结。")

        url, kwargs = mock_post.call_args[0][0], mock_post.call_args[1]
        self.assertEqual(url, "https://api.example.com/v1/chat/completions")
        self.assertEqual(kwargs["json"]["model"], "some-model")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-key")

    @patch("summarize.requests.post")
    def test_provider_error_becomes_summarize_error(self, mock_post):
        mock_post.side_effect = requests.ConnectionError("down")
        with patch.dict(os.environ, {"AI_API_KEY": "k"}, clear=True):
            with self.assertRaises(SummarizeError):
                summarize_results("news", RESULTS)

    @patch("summarize.requests.post")
    def test_malformed_response_becomes_summarize_error(self, mock_post):
        mock_post.return_value = Mock(
            raise_for_status=Mock(), json=Mock(return_value={"nope": True})
        )
        with patch.dict(os.environ, {"AI_API_KEY": "k"}, clear=True):
            with self.assertRaises(SummarizeError):
                summarize_results("news", RESULTS)


class FormatSummaryTest(unittest.TestCase):
    def test_appends_numbered_sources(self):
        text = format_summary("总结内容", RESULTS)
        self.assertIn("总结内容", text)
        self.assertIn("[1] Channel A\nhttps://t.me/a", text)
        self.assertIn("[2] Page B\nhttps://example.com/b", text)

    def test_respects_max_length(self):
        text = format_summary("长" * 500, RESULTS, max_length=600)
        self.assertLessEqual(len(text), 600)


if __name__ == "__main__":
    unittest.main()
