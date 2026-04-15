"""SEO Expert — business-agnostic web page SEO audit tool.

Usage:
    from seo_expert import parse_html_seo, run_all_seo_checks, fetch_page

    # Parse and check
    page = parse_html_seo(html_string, "https://example.com/")
    findings = run_all_seo_checks(page)

    # Or fetch + check
    html, status = await fetch_page("https://example.com", "/about")
    page = parse_html_seo(html, "https://example.com/about")
    findings = run_all_seo_checks(page)

    # With LLM content review
    from seo_expert.reviewer import ContentReviewer
    reviewer = ContentReviewer(llm)
    findings += await reviewer.review(page, rules)
"""

from seo_expert.checks import (
    SeoFinding,
    SeoPage,
    ImageInfo,
    HeadingInfo,
    LinkInfo,
    parse_html_seo,
    fetch_page,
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

__all__ = [
    "SeoFinding",
    "SeoPage",
    "ImageInfo",
    "HeadingInfo",
    "LinkInfo",
    "parse_html_seo",
    "fetch_page",
    "check_title",
    "check_meta_description",
    "check_h1",
    "check_images_alt",
    "check_canonical",
    "check_open_graph",
    "check_viewport",
    "check_lang_attribute",
    "check_heading_hierarchy",
    "check_internal_links",
    "check_structured_data",
    "run_all_seo_checks",
]

__version__ = "0.1.0"
