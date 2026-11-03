"""Owner-disabled deadlines are explicit inputs, never retroactive evidence."""
import json

import pytest

from tests.calculation.test_publication import publication_env, capture
from tests.collector.test_retention_foundation import env, market_template, add

POLICY = 'nav-disclosure-not-assessed-v1'


def test_disabled_deadline_policy_is_captured_and_changes_replay_identity(publication_env):
    from pam.calculation.publication import calculate
    old = capture(publication_env, data_status='FRESH')
    new = capture(publication_env, data_status='FRESH', nav_disclosure_policy=POLICY)
    assert 'nav_disclosure_policy' not in json.loads(old.manifest)
    assert json.loads(new.manifest)['nav_disclosure_policy'] == POLICY
    assert old.context_hash != new.context_hash and old.input_hash != new.input_hash
    assert calculate(old).risk.input_hash != calculate(new).risk.input_hash


@pytest.mark.parametrize('policy', ['', 'unchecked-v2', True, {}])
def test_capture_rejects_unknown_or_malformed_deadline_policy(publication_env, policy):
    with pytest.raises(ValueError, match='NAV_DISCLOSURE_POLICY'):
        capture(publication_env, data_status='FRESH', nav_disclosure_policy=policy)


def test_disabled_deadline_does_not_remove_conflict_protection(publication_env):
    first = add(publication_env, value='1')
    add(publication_env, value='2')
    saved = capture(publication_env, observation_ids=(first.pk,), data_status='FRESH',
        nav_disclosure_policy=POLICY, data_status_reason='NAV_DISCLOSURE_NOT_ASSESSED')
    manifest = json.loads(saved.manifest)
    assert (manifest['data_status'], manifest['data_status_reason']) == ('CONFLICT', 'UNRESOLVED_CONFLICT')
