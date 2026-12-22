"""Reviewed corrections apply only to their exact packaged WU016 revisions."""
from copy import deepcopy
from functools import cache
from hashlib import sha256
from importlib.resources import files
import json

from ..contracts import canonical

RESOURCE_SHA256 = 'fc73afba64286c3d3939d77fc2fb1f58c3a89ce61bfad6cd8ac336ced4ef1ebe'


@cache
def load_reviewed():
    raw = files('pam.market').joinpath('data/source04-reviewed-v2.json').read_bytes()
    data = json.loads(raw)
    if sha256(canonical(data).encode()).hexdigest() != RESOURCE_SHA256:
        raise ValueError('Reviewed SOURCE04 resource digest differs.')
    return data


@cache
def _by_revision():
    index = {}
    for rule in load_reviewed()['facts']:
        for revision in rule['supersedes']:
            index.setdefault((rule['share_code'], revision), []).append(rule)
    return index


def reviewed_events(event):
    if event.get('currency') == 'CNY' and event.get('revision'):
        for rule in _by_revision().get((event['share_code'], event['revision']), ()):
            yield dict(event, **deepcopy(rule), event_kind='CORRECTION', parser_version='SOURCE04_REVIEWED_V2')
    yield event
