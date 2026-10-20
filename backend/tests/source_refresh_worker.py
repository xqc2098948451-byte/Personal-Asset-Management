"""Test-only subprocess entry point. It is never imported by production code."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--action', choices=['reserve', 'claim', 'crash', 'network'], required=True)
    parser.add_argument('--attempt')
    parser.add_argument('--stage', default='')
    parser.add_argument('--barrier')
    parser.add_argument('--ready')
    parser.add_argument('--utc', default='2026-10-19T01:00:00+00:00')
    parser.add_argument('--mono', type=float)
    parser.add_argument('--profile')
    parser.add_argument('--ca')
    args = parser.parse_args()
    os.environ['DJANGO_SETTINGS_MODULE'] = 'pam.config.settings'
    import django
    django.setup()
    from pam.market import source_policy as p
    from pam.market import official_profiles
    utc = datetime.fromisoformat(args.utc)
    coordinator = p.SourceCoordinator(clock=lambda: p.ClockSample(utc, time.monotonic() if args.mono is None else args.mono))
    profile_id = 'CHINABOND_ABC_0002'
    if args.profile:
        # Trusted synthetic fixture registration, confined to this test process.
        profile = official_profiles.RegisteredProfile(**json.loads(args.profile))
        official_profiles._PROFILES = {profile.profile_id: profile}
        profile_id = profile.profile_id
    if args.ready:
        Path(args.ready).write_text('ready', encoding='ascii')
    if args.barrier:
        end = time.monotonic() + 20
        while not Path(args.barrier).exists():
            if time.monotonic() > end:
                raise RuntimeError('Synthetic process barrier timeout')
            time.sleep(.005)
    original = p.run_short_write
    calls = 0
    def crash_transaction(callback):
        nonlocal calls
        calls += 1
        target = 1 if args.stage == 'before_reserve_commit' else 3
        if calls == target and args.stage in {'before_reserve_commit', 'before_completion_commit'}:
            def die_inside():
                callback()
                os._exit(71)
            return original(die_inside)
        result = original(callback)
        if calls == 3 and args.stage == 'after_completion_commit':
            os._exit(71)
        return result
    if args.stage in {'before_reserve_commit', 'before_completion_commit', 'after_completion_commit'}:
        p.run_short_write = crash_transaction
    try:
        if args.action == 'network':
            import ssl
            from pam.market import official_network as network, official_transport as transport
            transport._resolve_public = lambda *_: '93.184.216.34'
            original_context = network._tls_context
            def context():
                value = original_context()
                value.load_verify_locations(cafile=args.ca)
                return value
            network._tls_context = context
            def die(*_args, **_kwargs):
                os._exit(71)
            if args.stage == 'during_dns':
                transport._resolve_public = die
            elif args.stage == 'during_tls':
                ssl.SSLSocket.do_handshake = die
            elif args.stage == 'before_write':
                ssl.SSLSocket.sendall = die
            elif args.stage == 'during_response':
                transport._receive = die
            result = transport.GenericOfficialSourceTransport(coordinator).request(profile_id, quotation_date='2026-10-19')
            print(json.dumps({'status': 'OK', 'body_sha256': result.sha256}), flush=True)
            return
        if args.action == 'claim':
            attempt = p._Attempt(UUID(args.attempt))
            coordinator._claim_send(attempt)
        else:
            attempt = coordinator.acquire_one_shot(profile_id)
            if args.stage in {'after_reserve_commit', 'before_claim'}:
                os._exit(71)
            if args.action == 'crash':
                coordinator._claim_send(attempt)
                if args.stage == 'after_claim':
                    os._exit(71)
                coordinator._complete(attempt, outcome='OK', feedback=(), wire=None)
        print(json.dumps({'status': 'OK', 'attempt': str(attempt.opportunity_id)}), flush=True)
    except (p.PolicyRejected, ValueError, RuntimeError) as error:
        # Only test-local closed categories; no arbitrary upstream exception text.
        reason = str(error) if isinstance(error, p.PolicyRejected) else type(error).__name__
        print(json.dumps({'status': 'REJECTED', 'reason': reason}), flush=True)


if __name__ == '__main__':
    main()
