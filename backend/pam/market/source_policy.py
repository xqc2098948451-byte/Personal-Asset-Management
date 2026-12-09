"""ACR014 durable opportunities. No networking, implicit bootstrap or recovery.

Private claim/completion interfaces are owned by official_transport's sole path.
The default Django application database is the only persistence authority; there
is intentionally no path/root/alias argument on any public entry point.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, time as wall_time, timezone
from email.utils import format_datetime, parsedate_to_datetime
import math
from pathlib import Path
import re
import time
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from django.db import connection

from pam.core.transactions import read_transaction, run_short_write
from pam.core.values import INT64_MAX
from .models import SourceRefreshPolicy, SourceRefreshState, SourceRefreshAttempt
from .official_profiles import CHINABOND_ABC_0002, QUOTE_SOURCE_PROFILES, quote_profile, registered_profile


def _attempt_policy_id(profile):
    # The existing unique spent-hour key is (policy, day, hour). Keep ABC's
    # ledger intact and give each sibling a separate FK identity under the
    # same operational policy. These rows never grant their own admission.
    if profile.policy_id == 'bond_refresh' and profile != CHINABOND_ABC_0002:
        return f'{profile.policy_id}:{profile.source_id}'
    return profile.policy_id


_BOND_ATTEMPT_POLICIES = tuple(_attempt_policy_id(profile) for profile in QUOTE_SOURCE_PROFILES.values())
_BOND_ATTEMPT_PARTITIONS = frozenset(_BOND_ATTEMPT_POLICIES) - {'bond_refresh'}


class PolicyRejected(RuntimeError):
    """Closed local reason only; never an upstream exception or raw metadata."""


@dataclass(frozen=True, slots=True)
class ClockSample:
    utc: datetime
    mono: float

    def validate(self):
        if (type(self.utc) is not datetime or self.utc.tzinfo is None or self.utc.utcoffset() != timedelta(0)
                or type(self.mono) not in {int, float} or not math.isfinite(self.mono) or self.mono < 0):
            raise PolicyRejected('CLOCK')
        return self


def system_clock():
    return ClockSample(datetime.now(timezone.utc), time.monotonic())


@dataclass(frozen=True, slots=True)
class _Attempt:
    opportunity_id: UUID


@dataclass(frozen=True, slots=True)
class _Claim:
    attempt: _Attempt
    profile: object
    policy_version: int
    local_date: object
    local_hour: int
    high_water: datetime
    utc_lower: datetime | None
    mono_lower: float
    claimed_sample: ClockSample
    approved_slot: datetime | None = None
    approved_repair: tuple | None = None


def initial_payload():
    return dict(schema=1, local_date=None, consumed_count=0, last_attempt=None, last_success=None,
        highest_utc=None, closed_at=None, interval_until=None, interval_seconds=0.0,
        retry_until=None, retry_seconds=0.0, debt_version=0, next_eligible=None,
        error='', metrics=dict(reserved=0, claimed=0, completed=0))


def _dt(value):
    if value is None:
        return None
    try:
        if type(value) is not str:
            raise ValueError
        result = datetime.fromisoformat(value)
        if result.tzinfo is None or result.utcoffset() != timedelta(0):
            raise ValueError
        return result
    except (ValueError, OverflowError):
        raise PolicyRejected('STATE') from None


def _iso(value):
    return value.isoformat() if value is not None else None


def _max_time(*values):
    return max((v for v in values if v is not None), default=None)


def _policy(identifier):
    try:
        p = SourceRefreshPolicy.objects.get(pk=identifier)
    except SourceRefreshPolicy.DoesNotExist:
        raise PolicyRejected('STATE') from None
    if ((p.policy_id not in {'fund_refresh', 'bond_refresh', *_BOND_ATTEMPT_PARTITIONS}
            and re.fullmatch(r'bond_reference_[0-9]{6,9}',p.policy_id)is None)
            or type(p.version) is not int or not 1 <= p.version <= INT64_MAX
            or (p.policy_id in _BOND_ATTEMPT_PARTITIONS and (p.version != 1 or p.enabled))
            or p.timezone != 'Asia/Shanghai' or p.active_start != '08:00:00' or p.active_end != '19:00:00'
            or type(p.min_interval_seconds) is not int or not 3600 <= p.min_interval_seconds <= 366 * 86400
            or type(p.max_opportunities_per_day) is not int or not 1 <= p.max_opportunities_per_day <= 12
            or type(p.enabled) is not bool):
        raise PolicyRejected('POLICY')
    return p


def _state(scope, identifier):
    key = f'{scope}:{identifier}'
    try:
        s = SourceRefreshState.objects.get(pk=key)
    except SourceRefreshState.DoesNotExist:
        raise PolicyRejected('STATE') from None
    d = s.payload
    if (s.scope != scope or s.identifier != identifier or type(s.generation) is not int or not 0 <= s.generation < INT64_MAX
            or s.status not in {'READY', 'PENDING', 'BLOCKED'}
            or (s.status == 'PENDING') != (s.pending_id is not None)
            or type(d) is not dict or set(d) != set(initial_payload()) or type(d['schema']) is not int or d['schema'] != 1):
        raise PolicyRejected('STATE')
    for key in ['consumed_count', 'debt_version']:
        if type(d[key]) is not int or not 0 <= d[key] < INT64_MAX:
            raise PolicyRejected('STATE')
    if d['consumed_count'] > 12 or (d['local_date'] is not None and (type(d['local_date']) is not str
            or re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', d['local_date']) is None)):
        raise PolicyRejected('STATE')
    for key in ['interval_seconds', 'retry_seconds']:
        if type(d[key]) not in {int, float} or not math.isfinite(d[key]) or not 0 <= d[key] <= 10 * 366 * 86400:
            raise PolicyRejected('STATE')
    for key in ['last_attempt', 'last_success', 'highest_utc', 'closed_at', 'interval_until', 'retry_until', 'next_eligible']:
        _dt(d[key])
    if (d['error'] not in {'', 'OK', 'NETWORK', 'CLOCK', 'INVALID_FEEDBACK', 'VALIDATION'}
            or type(d['metrics']) is not dict or set(d['metrics']) != {'reserved', 'claimed', 'completed'}
            or any(type(v) is not int or not 0 <= v < INT64_MAX for v in d['metrics'].values())):
        raise PolicyRejected('STATE')
    if scope == 'policy':
        try:
            day = date.fromisoformat(d['local_date']) if d['local_date'] else None
        except ValueError:
            raise PolicyRejected('STATE') from None
        actual = SourceRefreshAttempt.objects.filter(policy_id=identifier, local_date=day).count() if day else 0
        if actual != d['consumed_count']:
            raise PolicyRejected('STATE')
    binding = {'policy': 'policy_id', 'source': 'source_id', 'host': 'host_id'}[scope]
    active = list(SourceRefreshAttempt.objects.filter(**{binding: identifier},
        phase__in=['RESERVED', 'CLAIMED']).values_list('pk', flat=True)[:2])
    if (s.status == 'PENDING' and active != [s.pending_id]) or (s.status != 'PENDING' and active):
        raise PolicyRejected('STATE')
    return s


def _save(state):
    state.generation += 1
    state.save(update_fields=['generation', 'status', 'pending_id', 'payload'])


def _boundary(callback):
    if connection.in_atomic_block:
        raise PolicyRejected('PERSISTENCE')
    try:
        if connection.vendor == 'postgresql':
            from .postgresql import validate_durable_connection
            validate_durable_connection(connection)
        else:
            if not Path(str(connection.settings_dict['NAME'])).is_file():
                raise PolicyRejected('PERSISTENCE')
            with connection.cursor() as cursor:
                cursor.execute('PRAGMA synchronous=EXTRA')
                cursor.execute('PRAGMA synchronous')
                sync = cursor.fetchone()[0]
                cursor.execute('PRAGMA journal_mode')
                journal = cursor.fetchone()[0]
                cursor.execute('PRAGMA foreign_keys')
                fk = cursor.fetchone()[0]
            if sync != 3 or journal.lower() != 'delete' or fk != 1:
                raise PolicyRejected('PERSISTENCE')
        # No post-commit hook or network operation: capability is returned only
        # after this outermost DB-only transaction confirms a durable commit.
        return run_short_write(callback)
    except PolicyRejected:
        raise
    except Exception:
        # A failed commit/rollback may leave this connection's state uncertain.
        # A later call must use a healthy new reader, never this handle.
        try:
            connection.close()
        except Exception:
            pass
        raise PolicyRejected('PERSISTENCE') from None


def configure_policy(policy_id, *, expected_version, **changes):
    if (policy_id in _BOND_ATTEMPT_PARTITIONS
            or set(changes) - {'enabled', 'min_interval_seconds', 'max_opportunities_per_day'}):
        raise PolicyRejected('POLICY')
    def change():
        p, state = _policy(policy_id), _state('policy', policy_id)
        if p.version != expected_version:
            raise PolicyRejected('VERSION')
        if state.status != 'READY':
            raise PolicyRejected(state.status)
        if policy_id == 'bond_refresh' and SourceRefreshAttempt.objects.filter(
                policy_id__in=_BOND_ATTEMPT_POLICIES, phase__in=('RESERVED', 'CLAIMED')).exists():
            raise PolicyRejected('PENDING')
        if ('enabled' in changes and type(changes['enabled']) is not bool
                or 'min_interval_seconds' in changes and (type(changes['min_interval_seconds']) is not int or not 3600 <= changes['min_interval_seconds'] <= 366 * 86400)
                or 'max_opportunities_per_day' in changes and (type(changes['max_opportunities_per_day']) is not int or not 1 <= changes['max_opportunities_per_day'] <= 12)):
            raise PolicyRejected('POLICY')
        if p.version == INT64_MAX:
            raise PolicyRejected('VERSION')
        for key, value in changes.items():
            setattr(p, key, value)
        p.version += 1
        p.save(update_fields=[*changes, 'version'])
        return p.version
    return _boundary(change)


def _retry_after(values, wire, parsed):
    if values is None or type(values) is not tuple or len(values) > 16:
        raise PolicyRejected('INVALID_FEEDBACK')
    parsed.validate()
    if values and (wire is None or wire.validate().mono > parsed.mono):
        raise PolicyRejected('INVALID_FEEDBACK')
    delay, until = 0.0, None
    for value in values:
        if type(value) is not str or not 1 <= len(value) <= 128 or not value.isascii():
            raise PolicyRejected('INVALID_FEEDBACK')
        if re.fullmatch(r'[0-9]+', value, re.ASCII):
            seconds = int(value)
            deadline = parsed.utc + timedelta(seconds=seconds)
        else:
            try:
                deadline = parsedate_to_datetime(value)
                if deadline.tzinfo is None or deadline.utcoffset() != timedelta(0):
                    raise ValueError
                # The stdlib parser accepts ignored suffixes. Only a complete,
                # canonical IMF-fixdate is supported; ambiguous/obsolete forms
                # fail closed rather than silently discarding input.
                if format_datetime(deadline, usegmt=True) != value:
                    raise ValueError
                conservative_now = min(parsed.utc, wire.utc + timedelta(seconds=parsed.mono - wire.mono))
                seconds = max((deadline - conservative_now).total_seconds(), 0)
            except (ValueError, OverflowError, TypeError):
                raise PolicyRejected('INVALID_FEEDBACK') from None
        if not math.isfinite(seconds) or not 0 <= seconds <= 10 * 366 * 86400:
            raise PolicyRejected('INVALID_FEEDBACK')
        delay, until = max(delay, seconds), _max_time(until, deadline)
    return delay, until


class SourceCoordinator:
    def __init__(self, *, clock=system_clock, approved_slot=None, approved_repair=None):
        self._clock, self._last_mono, self._anchors = clock, None, {}
        self._approved_slot = None
        self._approved_repair = None
        if approved_repair is not None:
            if approved_slot is not None or type(approved_repair)is not dict or set(approved_repair)!={'operation_id','codes','starts_at','expires_at'}:
                raise ValueError('Exact reference repair window required.')
            v=approved_repair;codes=v['codes'];start,end=v['starts_at'],v['expires_at']
            try:
                UUID(v['operation_id']);ClockSample(start,0).validate();ClockSample(end,0).validate()
                valid=(type(codes)is list and 1<=len(codes)<=3 and len(set(codes))==len(codes)
                    and all(type(c)is str and re.fullmatch('[0-9]{6,9}',c)for c in codes)
                    and timedelta(0)<end-start<=timedelta(seconds=900))
            except (ValueError,TypeError,AttributeError,PolicyRejected):valid=False
            if not valid:raise ValueError('Bounded exact reference repair window required.')
            self._approved_repair=(v['operation_id'],start,end,tuple('bond_reference_'+c for c in sorted(codes)))
        if approved_slot is not None:self._bind_approved_slot(approved_slot)

    def _bind_approved_slot(self, approved_slot):
        # Sole dispatcher calls after validating the actual persisted JobRun.
        # Updating a slot never resets clock high-water or monotonic debts.
        from pam.jobs.collection_context import current
        from pam.jobs.collection_schedule import slots
        worker=current()
        independent=worker is not None and worker[0]=='abc-bond' and worker[1]==approved_slot
        if (self._approved_repair is not None or type(approved_slot) is not datetime or approved_slot.utcoffset() != timedelta(0)
                or (approved_slot not in slots('abc-bond',approved_slot.astimezone(ZoneInfo('Asia/Shanghai')).date()) if independent else
                    approved_slot.minute or approved_slot.second or approved_slot.microsecond
                    or not 8 <= approved_slot.astimezone(ZoneInfo('Asia/Shanghai')).hour <= 19)):
            raise ValueError('Exact admitted hourly source slot required.')
        self._approved_slot = approved_slot

    def _sample(self):
        value = self._clock().validate()
        if self._last_mono is not None and value.mono < self._last_mono:
            raise PolicyRejected('CLOCK')
        self._last_mono = value.mono
        return value

    def _rows(self, profile):
        return [_state('policy', _attempt_policy_id(profile)), _state('source', profile.source_id),
                _state('host', profile.host_id)]

    def _initialize_bank(self, profile, policy_id):
        if policy_id == profile.policy_id:
            return
        partition, created = SourceRefreshPolicy.objects.get_or_create(pk=policy_id)
        if partition.enabled or partition.version != 1:
            raise PolicyRejected('STATE')
        if created:
            for scope, identifier in (('policy', policy_id), ('source', profile.source_id)):
                SourceRefreshState.objects.get_or_create(key=f'{scope}:{identifier}', defaults={
                    'scope': scope, 'identifier': identifier, 'payload': initial_payload(),
                })

    def _attempt_profile(self, row):
        profile = registered_profile(row.profile_id)
        if (row.policy_id, row.source_id, row.host_id, row.profile_version) != (
                _attempt_policy_id(profile), profile.source_id, profile.host_id, profile.version):
            raise PolicyRejected('STATE')
        return profile

    def wait_for_quote_host(self, profile_id, *, sleep=time.sleep):
        """Wait only for normal host spacing. Reservation still checks all debts."""
        profile = quote_profile(profile_id=profile_id)
        with read_transaction():
            host = _state('host', profile.host_id)
            policy = _policy(profile.policy_id)
        if host.status != 'READY' or host.payload['closed_at'] is None:
            return
        sample = self._sample()
        utc_lower, mono_lower = self._debts(host, policy, sample)
        wait = max(0, (utc_lower - sample.utc).total_seconds() if utc_lower else 0, mono_lower - sample.mono)
        if 0 < wait <= profile.host_interval_seconds:
            sleep(wait)

    def _debts(self, state, policy, sample):
        d = state.payload
        from pam.jobs.collection_context import current
        worker=current()
        scheduled=bool(worker and worker[0]=='abc-bond' and policy.pk=='bond_refresh' and state.scope in ('policy','source'))
        interval = max(d['interval_seconds'], policy.min_interval_seconds if state.scope == 'policy' and d['closed_at'] else 0)
        repair_code=(self._approved_repair is not None and state.scope in('policy','source')
            and policy.pk in self._approved_repair[3])
        if repair_code or scheduled:
            # An exact short repair window waives only our internal per-code
            # hour cooldown. Host spacing and every server Retry-After remain.
            interval=5 if d['closed_at']else 0
        until = _max_time(None if repair_code or scheduled else _dt(d['interval_until']), _dt(d['retry_until']),
            _dt(d['closed_at']) + timedelta(seconds=interval) if d['closed_at'] else None)
        # Host/source debt belongs to the shared resource, not to the calling
        # policy's version. Sibling policies must observe the same anchor.
        key = (state.pk, d['debt_version'], policy.version if state.scope == 'policy' else 0)
        if key not in self._anchors:
            # A fresh worker carries the remaining wall-clock debt, not a new
            # full hour measured from construction. Never waive Retry-After.
            remaining=max(0,(until-sample.utc).total_seconds()) if until else 0
            self._anchors[key] = sample.mono + (remaining if worker else max(interval,d['retry_seconds']))
        return until, self._anchors[key]

    def _time_conditions(self, policy, sample, row=None):
        local = sample.utc.astimezone(ZoneInfo(policy.timezone))
        if self._approved_repair is not None:
            _,start,end,policies=self._approved_repair
            if policy.pk not in policies:return 'REPAIR_SCOPE'
            if not start<=sample.utc<=end:return 'WINDOW'
        elif self._approved_slot is not None:
            if not self._approved_slot <= sample.utc <= self._approved_slot + timedelta(seconds=900):
                return 'SLOT'
        elif not wall_time(8) <= local.time() <= wall_time(19):
            return 'WINDOW'
        if row is not None and (local.date() != row.local_date or local.hour != row.local_hour):
            return 'SLOT'
        return None

    def acquire_one_shot(self, profile_id):
        try:
            profile = registered_profile(profile_id)
        except ValueError:
            raise PolicyRejected('PROFILE') from None
        def reserve():
            policy = _policy(profile.policy_id)
            policy_id = _attempt_policy_id(profile)
            self._initialize_bank(profile, policy_id)
            states, sample = self._rows(profile), self._sample()
            reason = None
            if not policy.enabled:
                reason = 'DISABLED'
            for state in states:
                if state.status != 'READY':
                    reason = state.status
                if state.payload['highest_utc'] and sample.utc < _dt(state.payload['highest_utc']):
                    reason = 'CLOCK'
            reason = reason or self._time_conditions(policy, sample)
            if not reason:
                for state in states:
                    utc_lower, mono_lower = self._debts(state, policy, sample)
                    if sample.mono < mono_lower or utc_lower is not None and sample.utc < utc_lower:
                        reason = 'DEBT'
            local = sample.utc.astimezone(ZoneInfo(policy.timezone))
            if not reason:
                attempts = SourceRefreshAttempt.objects.filter(policy_id=policy_id, local_date=local.date())
                count = attempts.count()
                from pam.jobs.collection_context import current
                worker=current()
                maximum=min(policy.max_opportunities_per_day,9) if worker and worker[0]=='abc-bond' and policy.pk=='bond_refresh' else policy.max_opportunities_per_day
                if count >= maximum:
                    reason = 'DAILY'
                elif attempts.filter(local_hour=local.hour).exists():
                    reason = 'SLOT'
            for state in states:
                state.payload['highest_utc'] = _iso(_max_time(_dt(state.payload['highest_utc']), sample.utc))
            if reason:
                for state in states:
                    _save(state)
                return None, reason
            attempt = SourceRefreshAttempt.objects.create(policy_id=policy_id, policy_version=policy.version,
                profile_id=profile.profile_id, profile_version=profile.version, source_id=profile.source_id,
                host_id=profile.host_id, local_date=local.date(), local_hour=local.hour, reserved_at=sample.utc)
            for state in states:
                state.status, state.pending_id = 'PENDING', attempt.pk
                state.payload['last_attempt'] = _iso(sample.utc)
                state.payload['metrics']['reserved'] += 1
                if state.scope == 'policy':
                    state.payload['local_date'], state.payload['consumed_count'] = local.date().isoformat(), count + 1
                _save(state)
            return _Attempt(attempt.pk), None
        attempt, reason = _boundary(reserve)
        if reason:
            raise PolicyRejected(reason)
        return attempt

    def _claim_send(self, attempt):
        def claim():
            if type(attempt) is not _Attempt or type(attempt.opportunity_id) is not UUID:
                raise PolicyRejected('CLAIM')
            try:
                row = SourceRefreshAttempt.objects.get(pk=attempt.opportunity_id, phase='RESERVED')
            except SourceRefreshAttempt.DoesNotExist:
                raise PolicyRejected('CLAIM') from None
            profile = self._attempt_profile(row)
            policy, sample = _policy(profile.policy_id), self._sample()
            states = self._rows(profile)
            if (profile.version != row.profile_version or row.policy_version != policy.version or not policy.enabled
                    or any(s.status != 'PENDING' or s.pending_id != row.pk for s in states)):
                raise PolicyRejected('CLAIM')
            high = max(_dt(s.payload['highest_utc']) for s in states)
            reason = self._time_conditions(policy, sample, row)
            if sample.utc < high:
                reason = 'CLOCK'
            if reason:
                raise PolicyRejected(reason)
            debts = [self._debts(s, policy, sample) for s in states]
            utc_lower, mono_lower = _max_time(*(d[0] for d in debts)), max(d[1] for d in debts)
            if sample.mono < mono_lower or utc_lower is not None and sample.utc < utc_lower:
                raise PolicyRejected('DEBT')
            if SourceRefreshAttempt.objects.filter(pk=row.pk, phase='RESERVED').update(phase='CLAIMED', claimed_at=sample.utc) != 1:
                raise PolicyRejected('CLAIM')
            for state in states:
                state.payload['highest_utc'] = _iso(max(high, sample.utc))
                state.payload['metrics']['claimed'] += 1
                _save(state)
            return _Claim(attempt, profile, policy.version, row.local_date, row.local_hour,
                max(high, sample.utc), utc_lower, mono_lower, sample, self._approved_slot, self._approved_repair)
        return _boundary(claim)

    @staticmethod
    def _authorize(claim, sample):
        """Pure captured-condition check. The caller writes immediately afterward."""
        sample.validate()
        local = sample.utc.astimezone(ZoneInfo('Asia/Shanghai'))
        if (sample.utc < claim.high_water or sample.mono < max(claim.mono_lower, claim.claimed_sample.mono)
                or claim.utc_lower is not None and sample.utc < claim.utc_lower):
            raise PolicyRejected('CLOCK')
        if claim.approved_repair is not None:
            _,start,end,policies=claim.approved_repair
            in_window=claim.profile.policy_id in policies and start<=sample.utc<=end
        else:
            in_window = (claim.approved_slot <= sample.utc <= claim.approved_slot + timedelta(seconds=900)
                if claim.approved_slot is not None else wall_time(8) <= local.time() <= wall_time(19))
        if (local.date() != claim.local_date or local.hour != claim.local_hour or not in_window):
            raise PolicyRejected('SLOT')

    def _complete(self, attempt, *, outcome, feedback, wire=None):
        """Transport calls only after closing every network handle. No recovery API."""
        if outcome not in {'OK', 'NETWORK', 'CLOCK', 'VALIDATION'}:
            raise PolicyRejected('OUTCOME')
        def complete():
            row = SourceRefreshAttempt.objects.get(pk=attempt.opportunity_id)
            profile = self._attempt_profile(row)
            policy = _policy(profile.policy_id)
            states, sample = self._rows(profile), self._sample()
            if row.phase not in {'RESERVED', 'CLAIMED'} or any(s.status != 'PENDING' or s.pending_id != row.pk for s in states):
                raise PolicyRejected('COMPLETION')
            status, result = 'READY', outcome
            if any(_dt(s.payload['highest_utc']) > sample.utc for s in states):
                status, result = 'BLOCKED', 'CLOCK'
            try:
                delay, deadline = _retry_after(feedback, wire, sample)
            except (PolicyRejected, OverflowError):
                delay, deadline, status, result = 0, None, 'BLOCKED', 'INVALID_FEEDBACK'
            for state in states:
                d = state.payload
                interval = policy.min_interval_seconds if state.scope == 'policy' else (
                    profile.source_interval_seconds if state.scope == 'source' else profile.host_interval_seconds)
                d['interval_until'] = _iso(_max_time(_dt(d['interval_until']), sample.utc + timedelta(seconds=interval)))
                d['interval_seconds'] = interval
                old_remaining = max(0, (_dt(d['retry_until']) - sample.utc).total_seconds()) if d['retry_until'] else 0
                d['retry_until'] = _iso(_max_time(_dt(d['retry_until']), deadline))
                d['retry_seconds'] = max(old_remaining, delay)
                d['closed_at'], d['highest_utc'] = _iso(sample.utc), _iso(_max_time(_dt(d['highest_utc']), sample.utc, wire.utc if wire else None))
                d['debt_version'] += 1
                d['next_eligible'] = _iso(_max_time(_dt(d['interval_until']), _dt(d['retry_until'])))
                d['error'] = result
                d['metrics']['completed'] += 1
                if result == 'OK' and status == 'READY':
                    d['last_success'] = _iso(sample.utc)
                state.status, state.pending_id = status, None
                _save(state)
            SourceRefreshAttempt.objects.filter(pk=row.pk).update(phase='COMPLETED' if status == 'READY' else 'BLOCKED',
                completed_at=sample.utc, outcome=result)
            return status
        status = _boundary(complete)
        # Fresh full monotonic debt begins after the confirmed completion commit,
        # so slow persistence never consumes the next request's waiting period.
        sample = self._sample()
        profile = self._attempt_profile(SourceRefreshAttempt.objects.get(pk=attempt.opportunity_id))
        policy = _policy(profile.policy_id)
        for state in self._rows(profile):
            self._debts(state, policy, sample)
        if status != 'READY':
            raise PolicyRejected('BLOCKED')
