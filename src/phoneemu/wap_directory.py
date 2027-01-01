"""Validated, user-local cache of the 15pmm01.com WAP Gateway table."""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from http.client import HTTPSConnection, HTTPException
from ipaddress import ip_address
import json
from pathlib import Path
from queue import Empty, SimpleQueue
from tempfile import NamedTemporaryFile
from threading import Thread
from time import time

from .artifacts import user_data_root
from .wap_compatibility import ot715_compatibility
from .wap_gateway import format_gateway


DIRECTORY_HOST = '15pmm01.com'
REFRESH_INTERVAL = 30 * 24 * 60 * 60
MAX_BYTES = 256 * 1024
MAX_ENTRIES = 32
_HEADINGS = frozenset(('h1', 'h2', 'h3', 'h4', 'h5', 'h6'))


@dataclass(frozen=True)
class GatewayPreset:
    host: str
    port: int
    service: str
    qualifier: str
    description: str
    ot715_compatible: bool | None = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, 'ot715_compatible', ot715_compatibility(self.address))

    @property
    def address(self):
        return format_gateway(self.host, self.port)


# Snapshot of the Description column at https://15pmm01.com/wap/en/.
_BUNDLED_AT = int(datetime(2026, 12, 31, 3, 7, tzinfo=timezone.utc).timestamp())
_BUNDLED = (
    GatewayPreset('176.103.221.33', 9201, 'WAP Gateway', 'HTML phones', 'Classic WAP gateway'),
    GatewayPreset('91.216.248.124', 9201, 'WAP Lite Gateway', 'WML phones',
                  'For phones without HTML support (text only)'),
    GatewayPreset('62.84.172.85', 9201, 'WAP Extra Lite Gateway', 'Very old WML phones',
                  'For very memory-limited WML phones such as the Nokia 7110 (text only)'),
)


class _GatewayTable(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.heading = self.row = self.cell = None
        self.section = self.in_table = self.complete = False
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if self.complete:
            return
        if tag in _HEADINGS and not self.in_table:
            self.heading = []
        elif tag == 'table' and self.section:
            if self.in_table:
                raise ValueError('Nested WAP gateway table')
            self.in_table = True
        elif self.in_table:
            if tag == 'tr':
                self.row = []
            elif tag in ('th', 'td') and self.row is not None:
                self.cell = []
            elif tag == 'br' and self.cell is not None:
                self.cell.append('\n')

    def handle_endtag(self, tag):
        if tag in _HEADINGS and self.heading is not None:
            self.section = ' '.join(''.join(self.heading).split()).casefold() == 'wap gateway'
            self.heading = None
        elif tag == 'table' and self.in_table:
            if self.row is not None or self.cell is not None:
                raise ValueError('Incomplete WAP gateway row')
            self.in_table, self.complete = False, True
        elif self.in_table and tag in ('th', 'td') and self.cell is not None:
            self.row.append(''.join(self.cell).strip())
            self.cell = None
        elif self.in_table and tag == 'tr' and self.row is not None:
            if self.row:
                self.rows.append(self.row)
            self.row = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)
        elif self.heading is not None:
            self.heading.append(data)


def _preset(host, port, service, qualifier='', description='', *, detail=None, ot715_compatible=None):
    # Compatibility belongs to retained project evidence. Recompute it even
    # when reading an older saved value so cache age cannot freeze the verdict.
    if ot715_compatible is not None and type(ot715_compatible) is not bool:
        raise ValueError('Invalid cached OT-715 gateway compatibility')
    if detail is not None:
        # Older caches placed the service qualifier and description in one field.
        if not isinstance(detail, str):
            raise ValueError('Invalid cached WAP gateway detail')
        qualifier, separator, description = detail.partition(' · ')
        if not separator:
            qualifier, description = '', qualifier
    address = ip_address(host)
    if (not address.is_global or address.is_multicast or '%' in host
            or type(port) is not int or not 1 <= port <= 65535
            or not isinstance(service, str) or not 1 <= len(service) <= 100 or not service.isprintable()
            or any(not isinstance(text, str) or len(text) > 240 or text and not text.isprintable()
                   for text in (qualifier, description))):
        raise ValueError('Invalid WAP gateway entry')
    return GatewayPreset(str(address), port, service, qualifier, description)


def _check_entries(entries):
    if not 1 <= len(entries) <= MAX_ENTRIES or len({entry.address for entry in entries}) != len(entries):
        raise ValueError('Invalid WAP gateway list')
    return entries


def parse_gateway_table(markup):
    parser = _GatewayTable()
    try:
        parser.feed(markup)
        parser.close()
    except AssertionError as error:
        raise ValueError('Invalid WAP gateway HTML') from error
    headers = [name.casefold() for name in parser.rows[0]] if parser.rows else []
    if not parser.complete or len(headers) != 4 or set(headers) != {'service', 'ip', 'port', 'description'}:
        raise ValueError('WAP Gateway table not found')
    entries = []
    for row in parser.rows[1:]:
        if len(row) != 4:
            raise ValueError('Invalid WAP gateway row')
        fields = dict(zip(headers, row))
        port = fields['port']
        if not (port.isascii() and port.isdecimal() and len(port) <= 5):
            raise ValueError('Invalid WAP gateway port')
        title, _, qualifier = fields['service'].partition('\n')
        service = ' '.join(title.split())
        qualifier = ' '.join(qualifier.split())
        description = ' '.join(fields['description'].split())
        entries.append(_preset(fields['ip'], int(port), service, qualifier[:240].rstrip(),
                               description[:240].rstrip()))
    return _check_entries(tuple(entries))


def _download_table():
    connection = HTTPSConnection(DIRECTORY_HOST, timeout=8)
    try:
        connection.request('GET', '/wap/en/', headers={'Accept': 'text/html', 'User-Agent': 'Ogygia WAP directory'})
        response = connection.getresponse()
        if response.status != 200:
            raise OSError(f'HTTP {response.status}')
        return response.read(MAX_BYTES + 1)
    finally:
        connection.close()


def _read_cache(path):
    with path.open('rb') as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('WAP gateway cache is too large')
    cache = json.loads(data)
    stamp, rows = cache['fetched_at'], cache['gateways']
    if type(stamp) is not int or stamp < 0 or not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ENTRIES:
        raise ValueError('Invalid WAP gateway cache')
    datetime.fromtimestamp(stamp, timezone.utc)
    return stamp, _check_entries(tuple(_preset(**row) for row in rows))


def _save_cache(path, stamp, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            json.dump(dict(fetched_at=stamp, gateways=[asdict(row) for row in entries]), stream, indent=2)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class GatewayDirectory:
    """Refresh on demand off the UI thread and retain the last complete list."""

    def __init__(self, path=None, *, download=_download_table, clock=time):
        self.path = path if path is not None else user_data_root() / 'wap-gateway-directory.json'
        self.download, self.clock = download, clock
        self.fetched_at, self.entries = _BUNDLED_AT, _BUNDLED
        self.notice = ''
        self.refreshing = False
        self._last_attempt = None
        self._results = SimpleQueue()

    @property
    def last_updated(self):
        return datetime.fromtimestamp(self.fetched_at, timezone.utc).strftime('%Y-%m-%d %H:%M UTC')

    def open(self):
        try:
            stamp, entries = _read_cache(self.path)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
            if not self.notice:
                self.notice = 'Could not read the cache. Showing previous gateways.'
        else:
            if stamp >= self.fetched_at and (stamp, entries) != (self.fetched_at, self.entries):
                self.fetched_at, self.entries = stamp, entries
                self.notice = ''
        now = self.clock()
        if (now - self.fetched_at >= REFRESH_INTERVAL
                and (self._last_attempt is None or now - self._last_attempt >= REFRESH_INTERVAL)):
            self.refresh()

    def refresh(self):
        if self.refreshing:
            return
        self.refreshing = True
        self._last_attempt = self.clock()
        self.notice = 'Refreshing the 15pmm01.com directory…'
        Thread(target=self._refresh, daemon=True).start()

    def _refresh(self):
        try:
            data = self.download()
        except (OSError, HTTPException):
            self._results.put((None, 'Could not fetch the directory. Showing previous gateways.'))
            return
        try:
            if len(data) > MAX_BYTES:
                raise ValueError('WAP gateway page is too large')
            entries = parse_gateway_table(data.decode('utf-8-sig'))
        except ValueError:
            self._results.put((None, 'Invalid WAP gateway table. Showing previous gateways.'))
            return
        stamp = int(self.clock())
        try:
            _save_cache(self.path, stamp, entries)
        except OSError:
            self._results.put((None, 'Could not save the directory. Showing previous gateways.'))
            return
        self._results.put(((stamp, entries), 'Gateway directory refreshed.'))

    def poll(self):
        if not self.refreshing:
            return False
        try:
            snapshot, self.notice = self._results.get_nowait()
        except Empty:
            return False
        self.refreshing = False
        if snapshot is not None:
            self.fetched_at, self.entries = snapshot
        return True
