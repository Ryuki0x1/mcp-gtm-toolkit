"""Fetch public HTML while pinning the connection to a validated address."""
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPSConnection, HTTPException
import ipaddress
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit, urlunsplit

MAX_BYTES = 1_000_000
USER_AGENT = "NeelakantaLabsBot/1.0 (+https://neelakantalabs.com)"


class FetchError(ValueError):
    """The destination or its response cannot be safely processed."""


@dataclass(frozen=True)
class Page:
    url: str
    html: str
    ttfb_ms: int
    status: int


def public_target(url: str) -> tuple[str, int, str, list[str]]:
    if len(url) > 2048 or any(ord(c) < 33 or c == "\\" for c in url):
        raise FetchError("Invalid URL characters or length")
    try:
        parsed = urlsplit(url)
        scheme = parsed.scheme.lower()
        host = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise FetchError("Invalid URL") from exc
    if scheme not in ("http", "https") or not host or parsed.username is not None or parsed.password is not None:
        raise FetchError("Expected an HTTP(S) URL without credentials")
    if '%' in host or host.endswith('.'):
        raise FetchError("Unsupported host format")
    try:
        host = host.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise FetchError("Invalid hostname") from exc
    port = port if port is not None else (443 if scheme == "https" else 80)
    if port not in (80, 443):
        raise FetchError("Only ports 80 and 443 are allowed")
    try:
        addresses = sorted({entry[4][0] for entry in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)})
        if not addresses or any(not is_public_address(ip) for ip in addresses):
            raise FetchError("Destination must resolve only to public IP addresses")
    except (socket.gaierror, ValueError) as exc:
        if isinstance(exc, FetchError):
            raise
        raise FetchError("Could not resolve destination") from exc
    netloc = f"[{host}]" if ':' in host else host
    if port != (443 if scheme == 'https' else 80):
        netloc += f":{port}"
    clean = urlunsplit((scheme, netloc, parsed.path or '/', parsed.query, ''))
    return host, port, clean, addresses


def is_public_address(value: str) -> bool:
    if '%' in value:
        return False
    ip = ipaddress.ip_address(value)
    if not ip.is_global or ip.is_multicast or ip.is_reserved:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.is_site_local:
            return False
        # Reject IPv4-mapped and transition/translation ranges; their ultimate
        # destination can differ from the apparently public IPv6 address.
        blocked = ('::ffff:0:0/96', '64:ff9b::/96', '64:ff9b:1::/48', '2001::/32', '2002::/16')
        if any(ip in ipaddress.ip_network(network) for network in blocked):
            return False
    return True


class PinnedHTTP(HTTPConnection):
    def __init__(self, host: str, port: int, ip: str):
        super().__init__(host, port, timeout=10)
        self.ip = ip

    def connect(self):
        self.sock = socket.create_connection((self.ip, self.port), self.timeout)


class PinnedHTTPS(HTTPSConnection):
    def __init__(self, host: str, port: int, ip: str):
        super().__init__(host, port, timeout=10, context=ssl.create_default_context())
        self.ip = ip

    def connect(self):
        sock = socket.create_connection((self.ip, self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except Exception:
            sock.close()
            raise


def fetch_html(url: str) -> Page:
    for hop in range(4):
        host, port, current, addresses = public_target(url)
        parsed = urlsplit(current)
        connection = (PinnedHTTPS if parsed.scheme == 'https' else PinnedHTTP)(host, port, addresses[0])
        try:
            started = time.monotonic()
            path = urlunsplit(('', '', parsed.path, parsed.query, ''))
            connection.request('GET', path, headers={'User-Agent': USER_AGENT, 'Accept': 'text/html,application/xhtml+xml', 'Accept-Encoding': 'identity'})
            response = connection.getresponse()
            ttfb = round((time.monotonic() - started) * 1000)
            if response.status in (301, 302, 303, 307, 308):
                location = response.getheader('Location')
                if not location or hop == 3:
                    raise FetchError('Invalid or excessive redirects')
                url = urljoin(current, location)
                continue
            if response.status < 200 or response.status >= 300:
                raise FetchError(f'Website returned HTTP {response.status}')
            content_type = response.getheader('Content-Type', '').split(';', 1)[0].strip().lower()
            if content_type not in ('text/html', 'application/xhtml+xml'):
                raise FetchError('Response is not HTML')
            if response.getheader('Content-Encoding', 'identity').lower().strip() not in ('', 'identity'):
                raise FetchError('Unsupported content encoding')
            data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise FetchError('HTML response exceeds size limit')
            return Page(current, data.decode('utf-8', errors='replace'), ttfb, response.status)
        except (OSError, ssl.SSLError, HTTPException) as exc:
            raise FetchError('Website request failed') from exc
        finally:
            connection.close()
    raise FetchError('Too many redirects')
