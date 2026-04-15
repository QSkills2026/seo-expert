"""CLI entry point for standalone SEO audit.

Usage:
    seo-expert https://example.com
    seo-expert https://example.com --pages /,/about,/pricing
    seo-expert https://example.com --loop 60
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys

from seo_expert.checks import fetch_page, parse_html_seo, run_all_seo_checks

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("seo-expert")


async def audit_url(base_url: str, pages: list[str]) -> list[dict]:
    """Audit pages and return findings as dicts."""
    all_findings = []

    for path in pages:
        try:
            html, status = await fetch_page(base_url, path)
        except Exception as e:
            logger.error("Failed to fetch %s%s: %s", base_url, path, e)
            all_findings.append({
                "check_name": "fetch_error",
                "severity": "high",
                "detail": f"Cannot fetch {base_url}{path}: {e}",
                "page_url": f"{base_url}{path}",
                "recommendation": "Check if the URL is accessible.",
            })
            continue

        if status >= 400:
            all_findings.append({
                "check_name": "http_error",
                "severity": "high",
                "detail": f"{base_url}{path} returned HTTP {status}",
                "page_url": f"{base_url}{path}",
                "recommendation": "Fix the HTTP error.",
            })
            continue

        page = parse_html_seo(html, f"{base_url}{path}")
        findings = run_all_seo_checks(page)

        for f in findings:
            all_findings.append({
                "check_name": f.check_name,
                "severity": f.severity,
                "detail": f.detail,
                "page_url": f.page_url,
                "recommendation": f.recommendation,
            })

        logger.info("%s%s — %d issue(s)", base_url, path, len(findings))

    return all_findings


def print_report(findings: list[dict]) -> None:
    """Print a human-readable report."""
    if not findings:
        print("\nAll SEO checks passed. No issues found.")
        return

    severity_order = {"high": 0, "medium": 1, "low": 2}
    findings.sort(key=lambda f: severity_order.get(f["severity"], 9))

    print(f"\n--- {len(findings)} SEO Issues Found ---\n")
    for f in findings:
        sev = f["severity"].upper()
        print(f"  [{sev}] {f['check_name']}")
        print(f"    Page: {f['page_url']}")
        print(f"    {f['detail']}")
        if f.get("recommendation"):
            print(f"    Fix: {f['recommendation']}")
        print()


async def run_once(base_url: str, pages: list[str], output_json: bool = False) -> int:
    """Run audit once. Returns exit code (0=clean, 1=issues found)."""
    findings = await audit_url(base_url, pages)

    if output_json:
        print(json.dumps(findings, indent=2))
    else:
        print_report(findings)

    return 1 if findings else 0


async def run_loop(base_url: str, pages: list[str], interval_minutes: int) -> None:
    """Run audit in a loop."""
    run_count = 0
    while True:
        run_count += 1
        logger.info("--- Run #%d ---", run_count)
        await run_once(base_url, pages)
        logger.info("Next run in %d minutes...", interval_minutes)
        await asyncio.sleep(interval_minutes * 60)


def main():
    parser = argparse.ArgumentParser(
        description="SEO Expert — audit web pages for SEO best practices"
    )
    parser.add_argument("url", help="Base URL to audit (e.g. https://example.com)")
    parser.add_argument(
        "--pages", default="/",
        help="Comma-separated page paths to check (default: /)",
    )
    parser.add_argument(
        "--loop", type=int, metavar="MINUTES",
        help="Run continuously every N minutes",
    )
    parser.add_argument(
        "--json", action="store_true", dest="output_json",
        help="Output results as JSON",
    )
    args = parser.parse_args()

    pages = [p.strip() for p in args.pages.split(",")]

    if args.loop:
        asyncio.run(run_loop(args.url, pages, args.loop))
    else:
        exit_code = asyncio.run(run_once(args.url, pages, args.output_json))
        sys.exit(exit_code)


if __name__ == "__main__":
    main()
