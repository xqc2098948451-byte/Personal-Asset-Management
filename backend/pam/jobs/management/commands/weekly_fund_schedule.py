"""Produce or execute the digest-bound weekly fund schedule change."""
from hashlib import sha256
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Review or apply a forward fund schedule change against the sealed private config.'

    def add_arguments(self,parser):
        parser.add_argument('action',choices=('preview','apply','preview-stop','stop'))
        parser.add_argument('--config-root',required=True)
        parser.add_argument('--effective-from',required=True)
        parser.add_argument('--review-sha256')

    def handle(self,*args,**options):
        from pam.jobs import calendar_collection_policy, collection_scope as scope, weekly_fund_policy as weekly
        from pam.jobs.weekly_fund_switch import plan,execute
        from pam.jobs.trial_runtime import snapshot_trial_definitions
        from pam.market import calendar_scope,dividend_live_scope,dividend_return_scope,dividend_fee_scope,gold_scope,fund_return_scope
        root = Path(options['config_root'])
        action = options['action']
        try:
            for module in (scope,calendar_scope,dividend_live_scope,dividend_return_scope,dividend_fee_scope,gold_scope,fund_return_scope):
                module.load_from_config(root)
            if not calendar_collection_policy.enabled():
                raise ValueError('WEEKLY_FUND_CALENDAR_POLICY_MISSING')
            scope.require_live_setting(predecessor_only=True)
            manifest = weekly.expected_manifest(options['effective_from'])
            if weekly.enabled() and weekly._value != manifest:
                raise ValueError('WEEKLY_FUND_MANIFEST_PREIMAGE')
            if action.endswith('stop') and not weekly.enabled():
                raise ValueError('WEEKLY_FUND_ACTIVATION_MISSING')
            candidate = plan(scope.predecessor_rows(),manifest,stop=action.endswith('stop'))
            actual = snapshot_trial_definitions(static=True)
            if actual not in (candidate['before'],candidate['after']):
                raise ValueError('WEEKLY_FUND_DEFINITION_PREIMAGE')
            digest = sha256(scope.encoded(candidate)).hexdigest()
            before = {row['job_key']:row for row in candidate['before']}
            changes = {}
            for row in candidate['after']:
                prior = before.get(row['job_key'],{})
                if row != prior:
                    changes[row['job_key']] = {key:dict(before=prior.get(key),after=value)
                                               for key,value in row.items() if prior.get(key)!=value}
            result=dict(action=action,review_sha256=digest,policy=candidate['document'],changes=changes)
            if not action.startswith('preview'):
                result['changed_jobs']=execute(root,candidate,reviewed_sha256=options['review_sha256'])
        except (ValueError,OSError,TypeError,KeyError) as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(json.dumps(result,sort_keys=True))
