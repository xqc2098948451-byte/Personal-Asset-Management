"""Source routing and normalized metadata for the official calendar parsers."""

from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

from . import calendar_cn, calendar_us
from .calendar_contracts import NASDAQ_HEADLINES_RPC


@dataclass(frozen=True)
class CalendarSource:
    parse: Callable
    discover: Callable
    is_listing: Callable[[str, str], bool]


SOURCES = {
    'chinamoney': CalendarSource(calendar_cn.parse_cn, calendar_cn.discover_cn,
                                lambda url, path: path == '/ags/ms/cm-s-notice-query/contents'),
    'sse': CalendarSource(calendar_cn.parse_cn, calendar_cn.discover_cn, lambda url, path: path.endswith('/')),
    'sge': CalendarSource(calendar_cn.parse_cn, calendar_cn.discover_cn, lambda url, path: path == '/jjsnotice'),
    'nyse': CalendarSource(calendar_us.parse_us, calendar_us.discover_us,
                           lambda url, path: path.endswith('/summaries/filter')),
    'nasdaq': CalendarSource(calendar_us.parse_us, calendar_us.discover_us,
                             lambda url, path: path.lower() == '/rss.aspx' or url == NASDAQ_HEADLINES_RPC),
    'cifm': CalendarSource(calendar_us.parse_us, calendar_us.discover_us, lambda url, path: path.endswith('.xml')),
}


class CalendarEngine:
    def parse(self, request, body, at, validate_listing):
        source = SOURCES[request.source_key]
        if source.is_listing(request.url, urlsplit(request.url).path):
            validate_listing(request.source_key, body, url=request.url, at=at)
            return []
        return source.parse(request.source_key, request.url, body, at)

    def discover(self, request, body, at):
        return SOURCES[request.source_key].discover(request.source_key, request.url, body, at)
