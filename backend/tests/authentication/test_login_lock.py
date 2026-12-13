from django.contrib.auth import get_user_model
from django.db import connection
from django.utils.timezone import now

from tests.collector.test_retention_foundation import env, market_template


def test_verification_precedes_writer_and_rechecks_credentials(monkeypatch, rf, env):
    from pam.authentication import rate_limit

    events = []
    model = get_user_model()
    user = model.objects.create_user(username='owner', password='test-only-credential')
    check = model.check_password
    lock = rate_limit.lock_transaction_writes

    def verify(instance, password):
        assert not connection.in_atomic_block
        events.append('verify')
        assert check(instance, password)
        # Simulate a concurrent reset after the credential read.
        model.objects.filter(pk=user.pk).update(password='!disabled')
        return True

    def writer():
        events.append('lock')
        lock()

    monkeypatch.setattr(model, 'check_password', verify)
    monkeypatch.setattr(rate_limit, 'lock_transaction_writes', writer)
    assert rate_limit.authenticate_attempt(rf.post('/'), 'owner', 'test-only-credential', now()) == (None, None, 0)
    assert events == ['verify', 'lock']
