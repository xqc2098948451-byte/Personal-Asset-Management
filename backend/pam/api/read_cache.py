"""Bounded process-local read cache. Cache values never hold request envelopes."""
from collections import OrderedDict
from copy import deepcopy
from threading import Lock
from time import monotonic

from django.db import connection
from django.db.models import Count, Max
from django.utils import timezone


class ReadCache:
    def __init__(self, max_entries=64, ttl=60):
        self._entries = OrderedDict()
        self._lock = Lock()
        self._max_entries = max_entries
        self._ttl = ttl

    def get(self, key):
        key = (str(connection.settings_dict['NAME']), key)
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and entry[0] > monotonic():
                self._entries.move_to_end(key)
            else:
                self._entries.pop(key, None)
                entry = None
        if entry is not None:
            return deepcopy(entry[1])

    def put(self, key, value):
        key = (str(connection.settings_dict['NAME']), key)
        cached = deepcopy(value)
        with self._lock:
            self._entries[key] = (monotonic() + self._ttl, cached)
            self._entries.move_to_end(key)
            if len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def get_or_build(self, key, build, *, cacheable=bool):
        existing = self.get(key)
        if existing is not None:
            return existing
        value = build()
        if cacheable(value):
            self.put(key, value)
        return value


response_cache = ReadCache()


def publication_stamp(rows, at_field, *, at=None):
    if at is not None:
        rows = rows.filter(**{at_field + '__lte': at})
    # The count also advances for backdated publications and timestamp ties.
    stamp = rows.aggregate(latest=Max(at_field), count=Count('pk'))
    return stamp['latest'], stamp['count']


def valuation_stamp(owner_id):
    from pam.calculation.models import CurrentAssessment
    from pam.core.transactions import read_generation

    publication = CurrentAssessment.objects.filter(owner_id=owner_id).values_list('assessment_id', flat=True).first()
    return publication, read_generation()


def market_generation():
    from pam.market.models import MarketState

    return MarketState.objects.filter(pk=1).values_list('data_generation', flat=True).first()


def china_day(at=None):
    from zoneinfo import ZoneInfo

    return (at or timezone.now()).astimezone(ZoneInfo('Asia/Shanghai')).date()
