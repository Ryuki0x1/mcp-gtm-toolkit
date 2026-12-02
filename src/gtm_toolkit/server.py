"""MCP stdio entry point; stdout is reserved for protocol messages."""
import json
from functools import partial
from threading import BoundedSemaphore
import anyio
from mcp.server.fastmcp import FastMCP
from . import audit, notes

mcp = FastMCP('GTM and SEO Toolkit')
_fetch_slots = BoundedSemaphore(4)


def _bounded_fetch(func, value):
    if not _fetch_slots.acquire(blocking=False):
        raise ValueError('Too many website requests in progress; try again later')
    try:
        return func(value)
    finally:
        _fetch_slots.release()


async def _run_fetch(func, value):
    try:
        with anyio.fail_after(20):
            return await anyio.to_thread.run_sync(partial(_bounded_fetch, func, value), abandon_on_cancel=True)
    except TimeoutError as exc:
        raise ValueError('Website request timed out') from exc


@mcp.tool()
async def audit_webpage_seo(url: str) -> dict:
    """Inspect public HTML metadata, H1s, structured data presence, and response timing."""
    return await _run_fetch(audit.audit_webpage_seo, url)


@mcp.tool()
async def enrich_company_domain(domain: str) -> dict:
    """Extract homepage metadata, social links, and observable script indicators for a domain."""
    return await _run_fetch(audit.enrich_company_domain, domain)


@mcp.tool()
def save_lead_note(domain: str, category: str, summary: str) -> dict:
    """Save a short note in local SQLite. This writes to the configured local database."""
    return notes.save_lead_note(domain, category, summary)


@mcp.resource('notes://recent')
def recent_notes() -> str:
    """Read the 20 most recently saved local notes as JSON."""
    return json.dumps(notes.recent_notes(), ensure_ascii=False)


def main():
    mcp.run(transport='stdio')


if __name__ == '__main__':
    main()
