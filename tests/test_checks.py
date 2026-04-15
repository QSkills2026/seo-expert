"""Tests for SEO checking utilities."""

from __future__ import annotations

import pytest

from seo_expert import (
    SeoPage,
    SeoFinding,
    parse_html_seo,
    check_title,
    check_meta_description,
    check_h1,
    check_images_alt,
    check_canonical,
    check_open_graph,
    check_viewport,
    check_lang_attribute,
    check_heading_hierarchy,
    check_internal_links,
    check_structured_data,
    run_all_seo_checks,
)


# -- Fixtures --

GOOD_HTML = """\
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Best Portfolio Risk Dashboard | AI Monitor</title>
    <meta name="description" content="Track your portfolio risk in real-time with AI-powered alerts. Monitor options Greeks, stress tests, and position sizing across US and HK markets.">
    <link rel="canonical" href="https://example.com/">
    <meta property="og:title" content="AI Monitor - Portfolio Risk">
    <meta property="og:description" content="Track your portfolio risk in real-time.">
    <meta property="og:image" content="https://example.com/og.png">
    <script type="application/ld+json">
    {"@context":"https://schema.org","@type":"WebApplication","name":"AI Monitor"}
    </script>
</head>
<body>
    <h1>Portfolio Risk Dashboard</h1>
    <h2>Overview</h2>
    <p>Monitor your portfolio risk with AI-powered alerts.</p>
    <h2>Features</h2>
    <h3>Real-time Alerts</h3>
    <p>Get notified when risk levels change.</p>
    <img src="chart.png" alt="Portfolio risk chart">
    <img src="logo.png" alt="Company logo">
    <a href="/dashboard">Go to Dashboard</a>
    <a href="/settings">Settings</a>
</body>
</html>
"""

BAD_HTML = """\
<html>
<head>
    <title>Hi</title>
</head>
<body>
    <h1>First Title</h1>
    <h1>Second Title (duplicate!)</h1>
    <h3>Skipped h2!</h3>
    <img src="no-alt.png">
    <img src="another.png" alt="">
    <a href="">Empty link</a>
    <a href="#">Hash link</a>
</body>
</html>
"""

MINIMAL_HTML = """\
<html><head></head><body><p>Hello</p></body></html>
"""


class TestParseHtmlSeo:
    def test_parse_good_html(self):
        page = parse_html_seo(GOOD_HTML, "https://example.com/")
        assert page.title == "Best Portfolio Risk Dashboard | AI Monitor"
        assert "real-time" in page.meta_description
        assert page.canonical == "https://example.com/"
        assert page.lang == "en"
        assert page.has_viewport is True
        assert len(page.h1_tags) == 1
        assert len(page.headings) >= 4
        assert len(page.images) == 2
        assert len(page.internal_links) >= 2
        assert page.og_title == "AI Monitor - Portfolio Risk"
        assert page.og_description is not None
        assert page.og_image is not None
        assert len(page.structured_data) >= 1

    def test_parse_bad_html(self):
        page = parse_html_seo(BAD_HTML, "https://example.com/bad")
        assert page.title == "Hi"
        assert page.meta_description is None
        assert page.canonical is None
        assert page.lang is None
        assert page.has_viewport is False
        assert len(page.h1_tags) == 2
        assert len(page.images_without_alt) == 2

    def test_parse_minimal_html(self):
        page = parse_html_seo(MINIMAL_HTML, "https://example.com/min")
        assert page.title is None
        assert len(page.h1_tags) == 0


class TestTitleCheck:
    def test_good_title(self):
        page = parse_html_seo(GOOD_HTML, "https://example.com/")
        assert len(check_title(page)) == 0

    def test_missing_title(self):
        page = parse_html_seo(MINIMAL_HTML, "https://example.com/")
        findings = check_title(page)
        assert len(findings) == 1
        assert findings[0].severity == "high"

    def test_short_title(self):
        page = parse_html_seo(BAD_HTML, "https://example.com/")
        findings = check_title(page)
        assert any("short" in f.detail.lower() or "length" in f.detail.lower() for f in findings)


class TestMetaDescriptionCheck:
    def test_good_description(self):
        page = parse_html_seo(GOOD_HTML, "https://example.com/")
        assert len(check_meta_description(page)) == 0

    def test_missing_description(self):
        page = parse_html_seo(MINIMAL_HTML, "https://example.com/")
        findings = check_meta_description(page)
        assert len(findings) == 1
        assert findings[0].severity == "high"


class TestH1Check:
    def test_good_h1(self):
        page = parse_html_seo(GOOD_HTML, "https://example.com/")
        assert len(check_h1(page)) == 0

    def test_missing_h1(self):
        page = parse_html_seo(MINIMAL_HTML, "https://example.com/")
        assert len(check_h1(page)) == 1

    def test_duplicate_h1(self):
        page = parse_html_seo(BAD_HTML, "https://example.com/")
        findings = check_h1(page)
        assert any("multiple" in f.detail.lower() for f in findings)


class TestImagesAlt:
    def test_all_images_have_alt(self):
        page = parse_html_seo(GOOD_HTML, "https://example.com/")
        assert len(check_images_alt(page)) == 0

    def test_images_missing_alt(self):
        page = parse_html_seo(BAD_HTML, "https://example.com/")
        findings = check_images_alt(page)
        assert len(findings) == 1
        assert "2" in findings[0].detail


class TestCanonical:
    def test_has_canonical(self):
        page = parse_html_seo(GOOD_HTML, "https://example.com/")
        assert len(check_canonical(page)) == 0

    def test_missing_canonical(self):
        page = parse_html_seo(MINIMAL_HTML, "https://example.com/")
        assert len(check_canonical(page)) == 1


class TestOpenGraph:
    def test_has_og_tags(self):
        page = parse_html_seo(GOOD_HTML, "https://example.com/")
        assert len(check_open_graph(page)) == 0

    def test_missing_og_tags(self):
        page = parse_html_seo(MINIMAL_HTML, "https://example.com/")
        assert len(check_open_graph(page)) >= 1


class TestViewport:
    def test_has_viewport(self):
        page = parse_html_seo(GOOD_HTML, "https://example.com/")
        assert len(check_viewport(page)) == 0

    def test_missing_viewport(self):
        page = parse_html_seo(MINIMAL_HTML, "https://example.com/")
        assert len(check_viewport(page)) == 1


class TestLangAttribute:
    def test_has_lang(self):
        page = parse_html_seo(GOOD_HTML, "https://example.com/")
        assert len(check_lang_attribute(page)) == 0

    def test_missing_lang(self):
        page = parse_html_seo(MINIMAL_HTML, "https://example.com/")
        assert len(check_lang_attribute(page)) == 1


class TestHeadingHierarchy:
    def test_good_hierarchy(self):
        page = parse_html_seo(GOOD_HTML, "https://example.com/")
        assert len(check_heading_hierarchy(page)) == 0

    def test_skipped_level(self):
        page = parse_html_seo(BAD_HTML, "https://example.com/")
        findings = check_heading_hierarchy(page)
        assert len(findings) >= 1
        assert any("skip" in f.detail.lower() for f in findings)


class TestInternalLinks:
    def test_good_links(self):
        page = parse_html_seo(GOOD_HTML, "https://example.com/")
        assert len(check_internal_links(page)) == 0

    def test_empty_links(self):
        page = parse_html_seo(BAD_HTML, "https://example.com/")
        assert len(check_internal_links(page)) >= 1


class TestStructuredData:
    def test_has_structured_data(self):
        page = parse_html_seo(GOOD_HTML, "https://example.com/")
        assert len(check_structured_data(page)) == 0

    def test_missing_structured_data(self):
        page = parse_html_seo(MINIMAL_HTML, "https://example.com/")
        assert len(check_structured_data(page)) == 1


class TestRunAllChecks:
    def test_good_page_few_findings(self):
        page = parse_html_seo(GOOD_HTML, "https://example.com/")
        assert len(run_all_seo_checks(page)) == 0

    def test_bad_page_many_findings(self):
        page = parse_html_seo(BAD_HTML, "https://example.com/")
        assert len(run_all_seo_checks(page)) >= 5

    def test_minimal_page_findings(self):
        page = parse_html_seo(MINIMAL_HTML, "https://example.com/")
        assert len(run_all_seo_checks(page)) >= 6
