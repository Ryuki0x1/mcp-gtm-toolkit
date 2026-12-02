import json
import os
import socket
import sys

import anyio
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from gtm_toolkit import audit, fetch, notes, server


def addresses(*ips):
    return [(socket.AF_INET6 if ':' in ip else socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip, 443)) for ip in ips]


@pytest.mark.parametrize('url', ['file:///etc/passwd', 'http://user@example.com/', 'http://127.0.0.1/', 'https://example.com:8080/', 'https://example.com\\@evil.com/'])
def test_rejects_invalid_and_private_destinations(url, monkeypatch):
    monkeypatch.setattr(socket, 'getaddrinfo', lambda host, port, **kwargs: addresses('127.0.0.1') if host == '127.0.0.1' else addresses('93.184.216.34'))
    with pytest.raises(fetch.FetchError): fetch.public_target(url)


def test_rejects_mixed_public_and_private_dns(monkeypatch):
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **k: addresses('93.184.216.34', '::1'))
    with pytest.raises(fetch.FetchError): fetch.public_target('https://example.com/')


@pytest.mark.parametrize('ip', ['::1', '::ffff:8.8.8.8', '64:ff9b::808:808', '2002:0808:0808::1', '2001::1', 'ff02::1', 'fec0::1', 'fe80::1%3'])
def test_rejects_ipv6_special_and_transition_addresses(ip):
    assert not fetch.is_public_address(ip)


def test_rejects_zero_port(monkeypatch):
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **k: addresses('93.184.216.34'))
    with pytest.raises(fetch.FetchError): fetch.public_target('https://example.com:0/')


def test_malformed_metadata_does_not_break_analysis(monkeypatch):
    html = '<meta name><link rel="canonical" href="http://[broken"><a href="http://[broken">x</a><script src="http://[broken"></script><title>OK</title>'
    monkeypatch.setattr(audit, 'fetch_html', lambda url: fetch.Page('https://example.com/', html, 1, 200))
    assert audit.audit_webpage_seo('https://example.com')['title'] == 'OK'
    assert audit.enrich_company_domain('example.com')['social_links'] == []


def test_redirect_is_revalidated(monkeypatch):
    monkeypatch.setattr(socket, 'getaddrinfo', lambda host, port, **kwargs: addresses('127.0.0.1') if host == 'localhost' else addresses('93.184.216.34'))
    class Response:
        status = 302
        def getheader(self, name, default=None): return 'http://localhost/private'
    class Connection:
        def __init__(self, *args): pass
        def request(self, *args, **kwargs): pass
        def getresponse(self): return Response()
        def close(self): pass
    monkeypatch.setattr(fetch, 'PinnedHTTPS', Connection)
    with pytest.raises(fetch.FetchError): fetch.fetch_html('https://example.com/')


def test_audit_and_enrichment(monkeypatch):
    html = '''<html><head><title> Acme </title><meta name="description" content="Helpful tools"><link rel="canonical" href="/home"><script type="application/ld+json">{}</script><script src="https://www.googletagmanager.com/gtag.js"></script></head><body><h1>Hi</h1><a href="https://github.com/acme">GitHub</a><a href="https://evilgithub.com/no">Bad</a></body></html>'''
    monkeypatch.setattr(audit, 'fetch_html', lambda url: fetch.Page('https://example.com/', html, 42, 200))
    result = audit.audit_webpage_seo('https://example.com')
    assert (result['title'], result['h1_count'], result['canonical'], result['json_ld_present'], result['ttfb_ms']) == ('Acme', 1, 'https://example.com/home', True, 42)
    enriched = audit.enrich_company_domain('example.com')
    assert enriched['social_links'] == ['https://github.com/acme']
    assert enriched['detected_scripts'] == ['Google Analytics']


def test_notes_are_parameterized_and_bounded(tmp_path, monkeypatch):
    monkeypatch.setenv('GTM_DB_PATH', str(tmp_path / 'notes.db'))
    assert notes.recent_notes() == []
    assert not (tmp_path / 'notes.db').exists()
    notes.save_lead_note('example.com', 'research', "'); DROP TABLE notes; --")
    assert notes.recent_notes()[0]['summary'] == "'); DROP TABLE notes; --"
    with pytest.raises(ValueError): notes.save_lead_note('example.com/path', 'x', 'x')
    for i in range(22): notes.save_lead_note('example.com', 'test', str(i))
    assert len(notes.recent_notes()) == 20


def test_fetch_capacity_is_bounded():
    for _ in range(4):
        assert server._fetch_slots.acquire(blocking=False)
    try:
        with pytest.raises(ValueError, match='Too many website requests'):
            server._bounded_fetch(lambda value: value, 'example')
    finally:
        for _ in range(4):
            server._fetch_slots.release()


def test_real_stdio_mcp_roundtrip(tmp_path):
    async def run():
        env = {**os.environ, 'GTM_DB_PATH': str(tmp_path / 'mcp.db')}
        server = StdioServerParameters(command=sys.executable, args=['-m', 'gtm_toolkit.server'], env=env)
        async with stdio_client(server) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                listed = await session.list_tools()
                assert {t.name for t in listed.tools} == {'audit_webpage_seo', 'enrich_company_domain', 'save_lead_note'}
                for name, args in [('audit_webpage_seo', {'url': 'file:///etc/passwd'}), ('enrich_company_domain', {'domain': 'localhost/path'})]:
                    invalid = await session.call_tool(name, args)
                    assert invalid.isError
                result = await session.call_tool('save_lead_note', {'domain': 'example.com', 'category': 'test', 'summary': 'stdio verified'})
                assert not result.isError
                resource = await session.read_resource('notes://recent')
                assert json.loads(resource.contents[0].text)[0]['summary'] == 'stdio verified'
    anyio.run(run)
