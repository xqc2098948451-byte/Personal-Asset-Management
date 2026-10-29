"""Real disk/current bridge; fake age transport never qualifies native G3."""
import pytest

from tests.integration.test_market_backup_retirement import setup, publish
from tests.integration.test_split_market import env, market_template, history_env
from tests.integration.test_split_encryption import fake_age


def locked_verifier(module):
    verifier = getattr(module, '_verify_market_current_locked', None)
    assert callable(verifier), 'Native verification entry point for the held storage lock is missing'
    return verifier


def test_current_bridge_under_original_lock_and_public_nested_lock_refusal(history_env, tmp_path, fake_age):
    from pam.backup import retirement
    from pam.market.body_intents import storage_lock

    packages, restores, result = setup(history_env, tmp_path, fake_age)
    current = publish(retirement, result, packages, restores, history_env, 'bridge')
    assert retirement.verify_market_current(packages, owner=history_env['owner']) == current
    verify_locked = locked_verifier(retirement)
    with storage_lock():
        assert verify_locked(packages, owner=history_env['owner']) == current
        with pytest.raises(retirement.MarketLifecycleError) as blocked:
            retirement.verify_market_current(packages, owner=history_env['owner'])
        assert str(blocked.value.__cause__) == 'BODY_COORDINATION_BUSY'
        # Failed reentry must not release or invalidate the original operation.
        assert verify_locked(packages, owner=history_env['owner']) == current
    assert retirement.verify_market_current(packages, owner=history_env['owner']) == current


@pytest.mark.parametrize('fault', ['cipher', 'owner'])
def test_current_bridge_rechecks_cipher_bytes_and_owner(history_env, tmp_path, fake_age, fault):
    from pam.backup import retirement
    from pam.backup.encryption import EncryptionError
    from pam.market.body_intents import storage_lock

    packages, restores, result = setup(history_env, tmp_path, fake_age)
    current = publish(retirement, result, packages, restores, history_env, 'bridge')
    verify_locked = locked_verifier(retirement)
    pointer = packages / '.market-current' / 'current.json'
    pointer_before = pointer.read_bytes()
    owner = history_env['owner']
    if fault == 'cipher':
        (packages / (result.market_record.pk.hex + '.age')).write_bytes(b'changed-cipher')
    else:
        owner = None
    expected_error = EncryptionError if fault == 'cipher' else retirement.MarketLifecycleError
    with storage_lock():
        with pytest.raises(expected_error):
            verify_locked(packages, owner=owner)
    with pytest.raises(retirement.MarketLifecycleError):
        retirement.verify_market_current(packages, owner=owner)
    assert pointer.read_bytes() == pointer_before
    assert current['backup_id'] == str(result.market_record.pk)
