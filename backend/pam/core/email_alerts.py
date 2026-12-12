"""Durable rule notifications. SMTP runs only in the delivery worker."""
import logging
import os
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from zoneinfo import ZoneInfo

from django.db import DatabaseError, transaction
from django.db.models import F
from django.utils import timezone

from pam.market.models import SourceRefreshState
from pam.market.source_policy import initial_payload
from pam.strategy.models import AlertDelivery

RULES = {
    'survival': 'Survival reserve shortfall. Review cash top-up.',
    'drawdown': 'Rolling drawdown threshold reached.',
    'downshift': 'Goal reached. Tactical reservations paused.',
    'rearm_pending': 'Review tactical rearm. Manual confirmation required.',
    'fmsa': 'FMSA refresh failed.',
    'qdii': 'QDII purchase constraint unavailable or restricted.',
    'q1': 'Q1 cash queue can resume. Review the purchase limit.',
}


def enabled():
    return os.getenv('PAM_EMAIL_ALERTS_ENABLED', '').lower() in ('true', '1', 'yes', 'on')


def service_state(name):
    return SourceRefreshState.objects.select_for_update().get_or_create(key='source:' + name,
        defaults=dict(scope='source', identifier=name, payload=initial_payload()))[0]


@transaction.atomic
def record_service(name, outcome, now):
    row = service_state(name)
    row.generation += 1
    row.payload.update(last_attempt=now.isoformat(), error=outcome)
    if outcome == 'OK':
        row.payload['last_success'] = now.isoformat()
    row.save()


@transaction.atomic
def enqueue(rule, scope='', *, now=None):
    if rule not in RULES:
        raise ValueError('Unknown alert rule')
    now = now or timezone.now()
    service_state('email_alerts')
    if not enabled():
        return
    key = f'{rule}:{scope}'
    if AlertDelivery.objects.filter(rule_key=key, created_at__gt=now - timedelta(hours=24)).exists():
        return
    due = now
    if rule == 'q1':
        local = now.astimezone(ZoneInfo('Asia/Shanghai'))
        due = local.replace(hour=18, minute=0, second=0, microsecond=0)
        if due <= local:
            due += timedelta(days=1)
    return AlertDelivery.objects.create(rule_key=key, created_at=now, due_at=due)


def notify(rule, scope='', *, now=None):
    # The savepoint in enqueue isolates failures even during publication.
    try:
        return enqueue(rule, scope, now=now)
    except DatabaseError:
        logging.getLogger(__name__).warning('ALERT_ENQUEUE_FAILED')


def _send(batch):
    sender = os.environ['PAM_SMTP_USER']
    message = EmailMessage()
    message['From'] = sender
    message['To'] = os.environ['PAM_ALERT_TO']
    message['Subject'] = 'PAM daily digest' if batch[0].rule_key.startswith('q1:') else 'PAM alert'
    message.set_content('\n'.join(RULES[row.rule_key.split(':')[0]] for row in batch))
    with smtplib.SMTP_SSL(os.getenv('PAM_SMTP_HOST', 'smtp.163.com'),
            int(os.getenv('PAM_SMTP_PORT', '465')), timeout=15, context=ssl.create_default_context()) as smtp:
        smtp.login(sender, os.environ['PAM_SMTP_PASS'])
        if smtp.send_message(message):
            raise RuntimeError('Delivery refused')


def deliver_due(*, now=None):
    now = now or timezone.now()
    if not enabled():
        return 0
    sent = 0
    failed = False
    while True:
        with transaction.atomic():
            service_state('email_alerts')
            due = AlertDelivery.objects.filter(status__in=['PENDING', 'SENDING'], due_at__lte=now).order_by('pk')
            first = due.first()
            if not first:
                break
            batch = list(due.filter(rule_key__startswith='q1:')) if first.rule_key.startswith('q1:') else [first]
            rows = AlertDelivery.objects.filter(pk__in=[item.pk for item in batch])
            lease = now + timedelta(minutes=10)
            rows.update(status='SENDING', due_at=lease, attempts=F('attempts') + 1)
        claimed = rows.filter(status='SENDING', due_at=lease)
        try:
            _send(batch)
        except Exception:
            failed = True
            claimed.filter(attempts__gte=5).update(status='FAILED', error='SMTP_FAILURE')
            claimed.filter(attempts__lt=5).update(status='PENDING', error='SMTP_FAILURE')
        else:
            sent += claimed.update(status='SENT', sent_at=now, error='')
    if failed or sent:
        record_service('email_alerts', 'NETWORK' if failed else 'OK', now)
    return sent
