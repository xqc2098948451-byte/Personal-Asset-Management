from types import SimpleNamespace

import pytest


@pytest.mark.parametrize('legacy_call',[False,True])
@pytest.mark.parametrize('calendar',[False,True])
def test_only_verified_refusal_can_resume_original_borrowers(monkeypatch,tmp_path,legacy_call,calendar):
    from pam.config import trial_backup_finish as m
    from pam.config import trial_backup_outcome as outcomes
    from pam.jobs import calendar_collection_policy as policy
    monkeypatch.setattr(policy,'enabled',lambda:calendar)
    p = SimpleNamespace(schema_version=2, config_root=tmp_path)
    seen=[]
    monkeypatch.setattr(m,'assert_trial_operation_allowed',lambda *a,**k:None)
    monkeypatch.setattr(outcomes,'read_terminal',lambda *a,**k:seen.append('receipt') or {'mode':'daily'})
    monkeypatch.setattr(outcomes,'assert_terminal_drained',lambda *a,**k:seen.append('drain'))
    monkeypatch.setattr(outcomes,'assert_resume_safe',lambda *a,**k:seen.append('safety'))
    monkeypatch.setattr(m.subprocess,'run',lambda args,**k:seen.append(args))
    monkeypatch.setenv('EXIT_STATUS','75');monkeypatch.setenv('INVOCATION_ID','d'*32)
    kwargs={} if legacy_call else dict(exit_status='75',invocation='d'*32)
    assert m.finish_backup('success',profile_loader=lambda:p,**kwargs)
    assert seen[:3] == ['receipt','drain','safety']
    assert seen[3] == ['systemctl','--user','--no-block','start','pam-trial-monitor.timer','pam-scheduler.service']+(['pam-intraday-reference.timer'] if calendar else [])


def test_daily_completion_preserves_explicit_collection_pause(monkeypatch, tmp_path):
    from pam.config import trial_backup_finish as m

    (tmp_path / 'PG_COLLECTION_PAUSED').touch()
    profile = SimpleNamespace(schema_version=2, config_root=tmp_path)
    monkeypatch.setattr(m, 'assert_trial_operation_allowed', lambda *a, **k: None)
    calls = []
    monkeypatch.setattr(m.subprocess, 'run', lambda args, **kwargs: calls.append(args))
    assert m.finish_backup('success', profile_loader=lambda: profile, exit_status='0')
    assert calls == [['systemctl', '--user', '--no-block', 'start', 'pam-trial-monitor.timer']]


@pytest.mark.parametrize('safe',[True,False])
def test_failed_postgresql_backup_resumes_only_after_safety_proof(monkeypatch, tmp_path, safe, capsys):
    from pam.config import trial_backup_finish as m, trial_backup_outcome as outcomes
    from pam.config import postgresql_production
    from pam.jobs import calendar_collection_policy

    monkeypatch.setattr(m, 'assert_trial_operation_allowed', lambda *a, **k: None)
    monkeypatch.setattr(postgresql_production, 'production_postgresql_selected', lambda path: True)
    monkeypatch.setattr(calendar_collection_policy, 'enabled', lambda: True)
    calls = []
    monkeypatch.setattr(outcomes, 'assert_failed_operation_drained', lambda invocation: calls.append('drain'))

    def check(profile):
        calls.append('proof')
        if not safe:
            raise ValueError('BACKUP_RESUME_LIVE_STATE_UNSAFE')

    monkeypatch.setattr(outcomes, 'assert_resume_safe', check)
    monkeypatch.setattr(m.subprocess, 'run', lambda args, **kw: calls.append(args))
    profile = SimpleNamespace(schema_version=2, config_root=tmp_path)
    assert m.finish_backup('exit-code', profile_loader=lambda: profile, exit_status='1', invocation='a'*32) is safe
    assert calls[0] == 'drain' and calls[2] == 'proof'
    assert calls[1][-1] == 'pam-trial-monitor.timer'
    assert len(calls) == (4 if safe else 3)
    assert 'FAILED' in capsys.readouterr().out


@pytest.mark.parametrize('failure',['receipt','drain','safety'])
def test_invalid_refusal_never_resumes(failure,monkeypatch):
    from pam.config import trial_backup_finish as m
    from pam.config import trial_backup_outcome as outcomes
    monkeypatch.setattr(m,'assert_trial_operation_allowed',lambda *a,**k:None)
    def proof(name):
        def check(*a,**k):
            if name==failure:raise ValueError('synthetic unsafe')
            return {'mode':'daily'}
        return check
    monkeypatch.setattr(outcomes,'read_terminal',proof('receipt'))
    monkeypatch.setattr(outcomes,'assert_terminal_drained',proof('drain'))
    monkeypatch.setattr(outcomes,'assert_resume_safe',proof('safety'))
    calls=[]
    monkeypatch.setattr(m.subprocess,'run',lambda args,**k:calls.append(args))
    assert not m.finish_backup('success',profile_loader=lambda:SimpleNamespace(schema_version=2),
        exit_status='75',invocation='d'*32)
    assert calls==[]
