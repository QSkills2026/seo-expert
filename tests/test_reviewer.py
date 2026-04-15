"""Tests for LLM content reviewer."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from seo_expert import parse_html_seo
from seo_expert.reviewer import (
    ContentReviewer,
    ContentReviewRule,
    build_content_review_prompt,
    parse_content_review_response,
)


SAMPLE_HTML = """\
<html lang="en"><head><title>Test Page</title></head>
<body><h1>Hello</h1><p>Some content here.</p></body></html>
"""


class TestBuildPrompt:
    def test_includes_rule_and_content(self):
        page = parse_html_seo(SAMPLE_HTML, "https://example.com/")
        rule = ContentReviewRule(id="r1", name="keyword_check", description="Check keywords")
        prompt = build_content_review_prompt(rule, page)
        assert "keyword_check" in prompt
        assert "Check keywords" in prompt
        assert "example.com" in prompt


class TestParseResponse:
    def test_issue_found(self):
        response = """\
VERDICT: ISSUE
SEVERITY: medium
DETAIL: Content lacks keywords.
RECOMMENDATION: Add more keywords.
"""
        results = parse_content_review_response("r1", "test", response)
        assert len(results) == 1
        assert results[0]["verdict"] == "ISSUE"
        assert results[0]["severity"] == "medium"

    def test_ok_returns_empty(self):
        response = "VERDICT: OK\nDETAIL: Looks good."
        results = parse_content_review_response("r1", "test", response)
        assert len(results) == 0

    def test_unparseable_returns_empty(self):
        results = parse_content_review_response("r1", "test", "random text")
        assert len(results) == 0


class TestContentReviewer:
    @pytest.mark.asyncio
    async def test_review_returns_findings(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value = MagicMock(content="""\
VERDICT: ISSUE
SEVERITY: high
DETAIL: Page has no targeted keywords.
RECOMMENDATION: Add keywords.
""")
        reviewer = ContentReviewer(mock_llm)
        page = parse_html_seo(SAMPLE_HTML, "https://example.com/")
        rules = [ContentReviewRule(id="r1", name="keywords", description="Check keywords")]

        findings = await reviewer.review(page, rules)
        assert len(findings) == 1
        assert findings[0].severity == "high"
        assert "content_review:keywords" == findings[0].check_name

    @pytest.mark.asyncio
    async def test_review_ok_no_findings(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value = MagicMock(content="VERDICT: OK\nDETAIL: Good.")

        reviewer = ContentReviewer(mock_llm)
        page = parse_html_seo(SAMPLE_HTML, "https://example.com/")
        rules = [ContentReviewRule(id="r1", name="test", description="test")]

        findings = await reviewer.review(page, rules)
        assert len(findings) == 0
