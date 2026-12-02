"""Extract bounded, factual page observations without an LLM."""
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from .fetch import fetch_html


class MetadataParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts = []
        self.in_title = False
        self.h1_count = 0
        self.description = ''
        self.canonical = ''
        self.json_ld = False
        self.links = []
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == 'title': self.in_title = True
        if tag == 'h1': self.h1_count += 1
        if tag == 'meta' and (values.get('name') or '').lower() == 'description': self.description = values.get('content', '') or ''
        if tag == 'link' and 'canonical' in (values.get('rel', '') or '').lower().split(): self.canonical = values.get('href', '') or ''
        if tag == 'script':
            if (values.get('type', '') or '').lower().split(';')[0] == 'application/ld+json': self.json_ld = True
            if values.get('src'): self.scripts.append(values['src'])
        if tag == 'a' and values.get('href'): self.links.append(values['href'])

    def handle_endtag(self, tag):
        if tag == 'title': self.in_title = False

    def handle_data(self, data):
        if self.in_title: self.title_parts.append(data)


def inspect(url: str) -> tuple[dict, MetadataParser]:
    page = fetch_html(url)
    parser = MetadataParser()
    parser.feed(page.html)
    try:
        canonical = urljoin(page.url, parser.canonical)[:2048] if parser.canonical else None
    except ValueError:
        canonical = None
    return ({'url': page.url, 'status': page.status, 'title': ' '.join(' '.join(parser.title_parts).split())[:500],
             'meta_description': ' '.join(parser.description.split())[:1000], 'h1_count': parser.h1_count,
             'canonical': canonical,
             'json_ld_present': parser.json_ld, 'ttfb_ms': page.ttfb_ms}, parser)


def audit_webpage_seo(url: str) -> dict:
    return inspect(url)[0]


def enrich_company_domain(domain: str) -> dict:
    if not domain or any(c in domain for c in '/?#@') or '://' in domain:
        raise ValueError('Provide a domain only, without a URL, path, or credentials')
    metadata, parser = inspect('https://' + domain + '/')
    social_hosts = ('github.com', 'linkedin.com', 'twitter.com', 'x.com', 'youtube.com', 'facebook.com', 'instagram.com')
    links = []
    for link in parser.links:
        try:
            absolute = urljoin(metadata['url'], link)
            parsed = urlsplit(absolute)
            host = (parsed.hostname or '').lower()
        except ValueError:
            continue
        if parsed.scheme in ('http', 'https') and any(host == h or host.endswith('.' + h) for h in social_hosts):
            if absolute not in links: links.append(absolute[:2048])
    known = {'Google Analytics': ('googletagmanager.com', 'google-analytics.com'), 'Meta Pixel': ('connect.facebook.net',), 'Cloudflare Insights': ('static.cloudflareinsights.com',)}
    scripts = []
    for src in parser.scripts:
        try:
            scripts.append(urljoin(metadata['url'], src).lower())
        except ValueError:
            continue
    hosts = [(urlsplit(script).hostname or '').lower() for script in scripts]
    detected = [name for name, markers in known.items() if any(host == marker or host.endswith('.' + marker) for host in hosts for marker in markers)]
    if any(urlsplit(script).path.startswith('/_next/') and urlsplit(script).hostname == urlsplit(metadata['url']).hostname for script in scripts):
        detected.append('Next.js')
    return {'domain': domain.lower(), 'url': metadata['url'], 'title': metadata['title'], 'description': metadata['meta_description'], 'social_links': links[:20], 'detected_scripts': detected,
            'note': 'Description and script indicators are observations, not a verified company profile.'}
