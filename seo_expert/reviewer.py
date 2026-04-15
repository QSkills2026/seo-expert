"""LLM-powered SEO content review.

Optional module — requires langchain LLM dependencies.
Used for evaluating page content quality against custom SEO rules.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from seo_expert.checks import SeoPage, SeoFinding

logger = logging.getLogger(__name__)


@dataclass
class ContentReviewRule:
    """A custom SEO content review rule."""
    id: str
    name: str
    description: str
    severity: str = "medium"


def build_content_review_prompt(rule: ContentReviewRule, page: SeoPage) -> str:
    """Build an LLM prompt to review page content for SEO quality."""
    # Extract visible text from HTML (strip tags)
    text = re.sub(r"<[^>]+>", " ", page.raw_html)
    text = re.sub(r"\s+", " ", text).strip()
    text = text[:4000]  # Truncate to fit in context

    return f"""\
You are an SEO expert reviewing a web page for content quality.

## SEO Rule: {rule.name}
**ID**: {rule.id}
**Description**: {rule.description}
**Expected severity if violated**: {rule.severity}

## Page URL: {page.url}

## Page Title: {page.title or '(none)'}

## Page Headings:
{chr(10).join(f'h{h.level}: {h.text}' for h in page.headings)}

## Page Content (text):
{text}

## Instructions

Analyze the page content and determine if it satisfies the SEO rule above.

Respond in EXACTLY this format:

VERDICT: OK | ISSUE
SEVERITY: high | medium | low
DETAIL: <one paragraph explaining your finding>
RECOMMENDATION: <actionable suggestion>

- Use OK if the page satisfies the rule.
- Use ISSUE if there is an SEO problem.
- Only include SEVERITY and RECOMMENDATION for ISSUE verdicts.
"""


def parse_content_review_response(
    rule_id: str, rule_name: str, llm_response: str
) -> list[dict]:
    """Parse LLM content review response into structured findings."""
    verdict_match = re.search(r"VERDICT:\s*(OK|ISSUE)", llm_response, re.IGNORECASE)
    if not verdict_match:
        return []

    verdict = verdict_match.group(1).upper()
    if verdict == "OK":
        return []

    severity_match = re.search(r"SEVERITY:\s*(high|medium|low)", llm_response, re.IGNORECASE)
    severity = severity_match.group(1).lower() if severity_match else "medium"

    detail_match = re.search(
        r"DETAIL:\s*(.+?)(?=\nRECOMMENDATION:|$)", llm_response, re.DOTALL | re.IGNORECASE
    )
    detail = detail_match.group(1).strip() if detail_match else "No detail provided"

    recommendation_match = re.search(
        r"RECOMMENDATION:\s*(.+?)$", llm_response, re.DOTALL | re.IGNORECASE
    )
    recommendation = recommendation_match.group(1).strip() if recommendation_match else ""

    return [{
        "rule_id": rule_id,
        "rule_name": rule_name,
        "verdict": "ISSUE",
        "severity": severity,
        "detail": detail,
        "recommendation": recommendation,
    }]


class ContentReviewer:
    """LLM-powered content reviewer for custom SEO rules.

    Args:
        llm: A LangChain-compatible LLM (ChatOpenAI, ChatAnthropic, etc.)
    """

    def __init__(self, llm):
        self.llm = llm

    async def review(
        self, page: SeoPage, rules: list[ContentReviewRule]
    ) -> list[SeoFinding]:
        """Review page content against custom SEO rules.

        Returns SeoFinding objects for each issue found.
        """
        findings = []

        for rule in rules:
            prompt = build_content_review_prompt(rule, page)

            try:
                response = await self.llm.ainvoke(prompt)
                response_text = response.content if hasattr(response, "content") else str(response)
            except Exception as e:
                logger.error("Content review LLM failed for %s: %s", rule.name, e)
                continue

            parsed = parse_content_review_response(rule.id, rule.name, response_text)
            for item in parsed:
                findings.append(SeoFinding(
                    check_name=f"content_review:{rule.name}",
                    severity=item["severity"],
                    detail=item["detail"],
                    page_url=page.url,
                    recommendation=item["recommendation"],
                ))

        return findings
