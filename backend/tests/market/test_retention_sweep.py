from django.db import connection
from django.test.utils import CaptureQueriesContext

from tests.collector.test_retention_foundation import NOW, env, market_template


def test_sweep_validates_once_and_invalidates_on_protection_change(env):
    service = env['service']
    with service.sweep():
        with CaptureQueriesContext(connection) as queries:
            for key in ('a', 'b', 'c'):
                assert service._base(key, 'observation', NOW)[0].eligible
        for table in ('market_protectionowner', 'market_activescope'):
            assert sum(table in q['sql'].lower() for q in queries) == 1
        env['m'].ProtectionOwner.objects.create(name='unknown', version='owner-protocol-v1')
        assert service._base('d', 'body', NOW)[0].reason == 'UNKNOWN_OWNER'
    env['owners'].register('unknown', lambda _: True)
    assert service._base('e', 'body', NOW)[0].eligible
