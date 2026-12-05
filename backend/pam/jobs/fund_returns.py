"""One optional report lane under the existing lease, fencing and trial end."""
from django.utils import timezone
from .collection_tasks import scheduled_collector


def return_handler(profile, *, scope_checker=None):
    from pam.market import fund_return_scope as scope

    def collect(context, inputs):
        from pam.market.fund_return_collection import run_fund_return_collection

        args = dict(inputs)
        return run_fund_return_collection(at=timezone.now(), slot_at=args.pop('slot'), **args)

    return scheduled_collector(profile, collect, scope=scope, body_error='FUND_RETURN_BODY_ROOT',
                               scope_checker=scope_checker, recheck=False)
