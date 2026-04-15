"""SEO checking utilities: fetch HTML, parse, and evaluate SEO rules.

Business-agnostic — works with any web application. All checks are
based on universal SEO best practices.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

import httpx

logger = logging.getLogger(__name__)


# ── Data Structures ──────────────────────────────────────────────────────────


@dataclass
class SeoFinding:
    """A single SEO issue found on a page."""
    check_name: str
    severity: str  # "high" | "medium" | "low"
    detail: str
    page_url: str
    recommendation: str = ""


@dataclass
class ImageInfo:
    src: str
    alt: str | None


@dataclass
class HeadingInfo:
    level: int  # 1-6
    text: str


@dataclass
class LinkInfo:
    href: str
    text: str
    is_internal: bool


@dataclass
class SeoPage:
    """Parsed SEO-relevant data from an HTML page."""
    url: str
    title: str | None = None
    meta_description: str | None = None
    canonical: str | None = None
    lang: str | None = None
    has_viewport: bool = False
    h1_tags: list[str] = field(default_factory=list)
    headings: list[HeadingInfo] = field(default_factory=list)
    images: list[ImageInfo] = field(default_factory=list)
    images_without_alt: list[ImageInfo] = field(default_factory=list)
    internal_links: list[LinkInfo] = field(default_factory=list)
    external_links: list[LinkInfo] = field(default_factory=list)
    empty_links: list[str] = field(default_factory=list)
    og_title: str | None = None
    og_description: str | None = None
    og_image: str | None = None
    structured_data: list[dict] = field(default_factory=list)
    raw_html: str = ""


# ── HTML Parser ──────────────────────────────────────────────────────────────


class _SeoHtmlParser(HTMLParser):
    """SAX-style parser that collects SEO-relevant data from HTML."""

    def __init__(self, base_url: str):
        super().__init__()
        self.base_url = base_url.rstrip("/")
        self.page = SeoPage(url=base_url)

        # Parser state
        self._in_title = False
        self._title_parts: list[str] = []
        self._in_heading: int | None = None  # heading level or None
        self._heading_parts: list[str] = []
        self._in_a = False
        self._current_link_href: str | None = None
        self._link_text_parts: list[str] = []
        self._in_script_ld_json = False
        self._script_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_dict = {k: v for k, v in attrs}
        tag_lower = tag.lower()

        if tag_lower == "html":
            self.page.lang = attr_dict.get("lang")

        elif tag_lower == "title":
            self._in_title = True
            self._title_parts = []

        elif tag_lower == "meta":
            name = (attr_dict.get("name") or "").lower()
            prop = (attr_dict.get("property") or "").lower()
            content = attr_dict.get("content", "")

            if name == "description":
                self.page.meta_description = content
            elif name == "viewport":
                self.page.has_viewport = True
            elif prop == "og:title":
                self.page.og_title = content
            elif prop == "og:description":
                self.page.og_description = content
            elif prop == "og:image":
                self.page.og_image = content

        elif tag_lower == "link":
            rel = (attr_dict.get("rel") or "").lower()
            href = attr_dict.get("href", "")
            if rel == "canonical" and href:
                self.page.canonical = href

        elif tag_lower in ("h1", "h2", "h3", "h4", "h5", "h6"):
            level = int(tag_lower[1])
            self._in_heading = level
            self._heading_parts = []

        elif tag_lower == "img":
            src = attr_dict.get("src", "")
            alt = attr_dict.get("alt")
            img = ImageInfo(src=src, alt=alt)
            self.page.images.append(img)
            if alt is None or alt.strip() == "":
                self.page.images_without_alt.append(img)

        elif tag_lower == "a":
            href = attr_dict.get("href", "")
            self._in_a = True
            self._current_link_href = href
            self._link_text_parts = []

        elif tag_lower == "script":
            script_type = (attr_dict.get("type") or "").lower()
            if script_type == "application/ld+json":
                self._in_script_ld_json = True
                self._script_parts = []

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()

        if tag_lower == "title":
            self._in_title = False
            self.page.title = "".join(self._title_parts).strip()

        elif tag_lower in ("h1", "h2", "h3", "h4", "h5", "h6"):
            if self._in_heading is not None:
                level = self._in_heading
                text = "".join(self._heading_parts).strip()
                heading = HeadingInfo(level=level, text=text)
                self.page.headings.append(heading)
                if level == 1:
                    self.page.h1_tags.append(text)
                self._in_heading = None

        elif tag_lower == "a":
            if self._in_a and self._current_link_href is not None:
                href = self._current_link_href
                text = "".join(self._link_text_parts).strip()

                if not href or href == "#":
                    self.page.empty_links.append(href)
                else:
                    is_internal = self._is_internal_link(href)
                    link = LinkInfo(href=href, text=text, is_internal=is_internal)
                    if is_internal:
                        self.page.internal_links.append(link)
                    else:
                        self.page.external_links.append(link)

            self._in_a = False
            self._current_link_href = None

        elif tag_lower == "script":
            if self._in_script_ld_json:
                self._in_script_ld_json = False
                raw = "".join(self._script_parts).strip()
                if raw:
                    try:
                        data = json.loads(raw)
                        self.page.structured_data.append(data)
                    except json.JSONDecodeError:
                        pass

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)
        if self._in_heading is not None:
            self._heading_parts.append(data)
        if self._in_a:
            self._link_text_parts.append(data)
        if self._in_script_ld_json:
            self._script_parts.append(data)

    def _is_internal_link(self, href: str) -> bool:
        """Check if a link is internal (same domain or relative)."""
        if href.startswith("/") and not href.startswith("//"):
            return True
        if href.startswith(self.base_url):
            return True
        if not href.startswith("http"):
            return True
        return False


def parse_html_seo(html: str, url: str) -> SeoPage:
    """Parse HTML content and extract SEO-relevant data."""
    parser = _SeoHtmlParser(url)
    parser.page.raw_html = html
    parser.feed(html)
    return parser.page


# ── Page Fetching ────────────────────────────────────────────────────────────


async def fetch_page(base_url: str, path: str = "/") -> tuple[str, int]:
    """Fetch a page from the target URL. Returns (html, status_code).

    Raises on network error.
    """
    url = base_url.rstrip("/") + path
    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": "SeoExpertBot/1.0"},
    ) as client:
        response = await client.get(url)
        return response.text, response.status_code


# ── SEO Checks ───────────────────────────────────────────────────────────────

# Each check function takes an SeoPage and returns a list of SeoFinding.


def check_title(page: SeoPage) -> list[SeoFinding]:
    """Check title tag presence and length (30-60 chars recommended)."""
    findings = []
    if not page.title:
        findings.append(SeoFinding(
            check_name="title_missing",
            severity="high",
            detail="Page is missing a <title> tag.",
            page_url=page.url,
            recommendation="Add a descriptive <title> tag with 30-60 characters.",
        ))
    elif len(page.title) < 20:
        findings.append(SeoFinding(
            check_name="title_too_short",
            severity="medium",
            detail=f"Title is too short ({len(page.title)} chars): '{page.title}'. "
                   f"Recommended length is 30-60 characters.",
            page_url=page.url,
            recommendation="Expand the title to include relevant keywords and be 30-60 characters.",
        ))
    elif len(page.title) > 70:
        findings.append(SeoFinding(
            check_name="title_too_long",
            severity="low",
            detail=f"Title is too long ({len(page.title)} chars). "
                   f"Search engines may truncate it. Recommended: 30-60 characters.",
            page_url=page.url,
            recommendation="Shorten the title to under 60 characters.",
        ))
    return findings


def check_meta_description(page: SeoPage) -> list[SeoFinding]:
    """Check meta description presence and length (120-160 chars)."""
    findings = []
    if not page.meta_description:
        findings.append(SeoFinding(
            check_name="meta_description_missing",
            severity="high",
            detail="Page is missing a meta description tag.",
            page_url=page.url,
            recommendation="Add a <meta name='description'> with 120-160 characters "
                           "summarizing the page content.",
        ))
    elif len(page.meta_description) < 70:
        findings.append(SeoFinding(
            check_name="meta_description_short",
            severity="low",
            detail=f"Meta description is short ({len(page.meta_description)} chars). "
                   f"Recommended: 120-160 characters.",
            page_url=page.url,
            recommendation="Expand the meta description to 120-160 characters.",
        ))
    elif len(page.meta_description) > 170:
        findings.append(SeoFinding(
            check_name="meta_description_long",
            severity="low",
            detail=f"Meta description is long ({len(page.meta_description)} chars). "
                   f"May be truncated. Recommended: 120-160 characters.",
            page_url=page.url,
            recommendation="Shorten the meta description to under 160 characters.",
        ))
    return findings


def check_h1(page: SeoPage) -> list[SeoFinding]:
    """Check H1 tag: should exist, be unique, and not empty."""
    findings = []
    if not page.h1_tags:
        findings.append(SeoFinding(
            check_name="h1_missing",
            severity="high",
            detail="Page has no <h1> tag.",
            page_url=page.url,
            recommendation="Add a single <h1> tag with the page's primary heading.",
        ))
    elif len(page.h1_tags) > 1:
        findings.append(SeoFinding(
            check_name="h1_multiple",
            severity="medium",
            detail=f"Page has multiple <h1> tags ({len(page.h1_tags)}): "
                   f"{page.h1_tags}. Use only one <h1> per page.",
            page_url=page.url,
            recommendation="Keep only one <h1> tag. Use <h2>/<h3> for sub-headings.",
        ))
    elif page.h1_tags[0].strip() == "":
        findings.append(SeoFinding(
            check_name="h1_empty",
            severity="medium",
            detail="The <h1> tag is empty.",
            page_url=page.url,
            recommendation="Add descriptive text to the <h1> tag.",
        ))
    return findings


def check_images_alt(page: SeoPage) -> list[SeoFinding]:
    """Check that all images have alt attributes."""
    findings = []
    if page.images_without_alt:
        count = len(page.images_without_alt)
        srcs = [img.src for img in page.images_without_alt[:5]]
        findings.append(SeoFinding(
            check_name="images_missing_alt",
            severity="medium",
            detail=f"{count} image(s) missing alt attribute: {srcs}",
            page_url=page.url,
            recommendation="Add descriptive alt text to all <img> tags for "
                           "accessibility and SEO.",
        ))
    return findings


def check_canonical(page: SeoPage) -> list[SeoFinding]:
    """Check for canonical URL tag."""
    findings = []
    if not page.canonical:
        findings.append(SeoFinding(
            check_name="canonical_missing",
            severity="medium",
            detail="Page is missing a canonical URL (<link rel='canonical'>).",
            page_url=page.url,
            recommendation="Add a <link rel='canonical' href='...'> tag to "
                           "prevent duplicate content issues.",
        ))
    return findings


def check_open_graph(page: SeoPage) -> list[SeoFinding]:
    """Check Open Graph tags for social sharing."""
    findings = []
    missing = []
    if not page.og_title:
        missing.append("og:title")
    if not page.og_description:
        missing.append("og:description")
    if not page.og_image:
        missing.append("og:image")
    if missing:
        findings.append(SeoFinding(
            check_name="open_graph_incomplete",
            severity="low",
            detail=f"Missing Open Graph tags: {', '.join(missing)}. "
                   f"Social sharing previews will be degraded.",
            page_url=page.url,
            recommendation="Add og:title, og:description, and og:image meta tags.",
        ))
    return findings


def check_viewport(page: SeoPage) -> list[SeoFinding]:
    """Check for viewport meta tag (mobile-friendliness)."""
    findings = []
    if not page.has_viewport:
        findings.append(SeoFinding(
            check_name="viewport_missing",
            severity="high",
            detail="Page is missing viewport meta tag. Not mobile-friendly.",
            page_url=page.url,
            recommendation="Add <meta name='viewport' content='width=device-width, "
                           "initial-scale=1'> for mobile responsiveness.",
        ))
    return findings


def check_lang_attribute(page: SeoPage) -> list[SeoFinding]:
    """Check for lang attribute on <html> tag."""
    findings = []
    if not page.lang:
        findings.append(SeoFinding(
            check_name="lang_missing",
            severity="medium",
            detail="<html> tag is missing the lang attribute.",
            page_url=page.url,
            recommendation="Add lang attribute (e.g. <html lang='en'>) for "
                           "search engine language detection.",
        ))
    return findings


def check_heading_hierarchy(page: SeoPage) -> list[SeoFinding]:
    """Check heading hierarchy (h1 -> h2 -> h3, no skipping levels)."""
    findings = []
    if len(page.headings) < 2:
        return findings

    for i in range(1, len(page.headings)):
        prev_level = page.headings[i - 1].level
        curr_level = page.headings[i].level
        # It's OK to go up (e.g., h3 -> h2) or stay same
        # Only a problem if we skip down (e.g., h1 -> h3)
        if curr_level > prev_level + 1:
            findings.append(SeoFinding(
                check_name="heading_hierarchy_skip",
                severity="low",
                detail=f"Heading hierarchy skips from h{prev_level} to h{curr_level}. "
                       f"'{page.headings[i].text}' should be h{prev_level + 1}.",
                page_url=page.url,
                recommendation="Maintain proper heading hierarchy "
                               "(h1 -> h2 -> h3) without skipping levels.",
            ))
            break  # Report only the first skip

    return findings


def check_internal_links(page: SeoPage) -> list[SeoFinding]:
    """Check internal link quality."""
    findings = []
    if page.empty_links:
        findings.append(SeoFinding(
            check_name="empty_links",
            severity="medium",
            detail=f"{len(page.empty_links)} link(s) with empty or '#' href found.",
            page_url=page.url,
            recommendation="Replace empty href values with actual page URLs.",
        ))
    return findings


def check_structured_data(page: SeoPage) -> list[SeoFinding]:
    """Check for structured data (JSON-LD)."""
    findings = []
    if not page.structured_data:
        findings.append(SeoFinding(
            check_name="structured_data_missing",
            severity="low",
            detail="No structured data (JSON-LD) found on the page.",
            page_url=page.url,
            recommendation="Add JSON-LD structured data (Schema.org) to enable "
                           "rich search results.",
        ))
    return findings


# ── Aggregate ────────────────────────────────────────────────────────────────


ALL_CHECKS = [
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
]


def run_all_seo_checks(page: SeoPage) -> list[SeoFinding]:
    """Run all built-in SEO checks on a parsed page."""
    findings = []
    for check_fn in ALL_CHECKS:
        findings.extend(check_fn(page))
    return findings
