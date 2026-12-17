"""Durable rule notifications. SMTP runs only in the delivery worker."""
import logging
import os
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from uuid import uuid4
from zoneinfo import ZoneInfo

from django.db import DatabaseError, transaction
from django.db.models import F
from django.utils import timezone

from pam.market.models import SourceRefreshState
from pam.market.source_policy import initial_payload
from pam.strategy.models import AlertDelivery

RULES = {
    'survival': ('生存底线储备不足', '请核对近期支出、偿债计划与可用现金。'),
    'drawdown': ('滚动回撤达到预警阈值', '请检查估值日期、资产回撤和风险限额。'),
    'downshift': ('目标已达成，战术预留暂停', '请复核目标和后续资金安排。'),
    'rearm_pending': ('战术资金恢复等待确认', '请在计算参数页核对条件并手动确认。'),
    'fmsa': ('跨库行情与估值同步失败', '请在系统监控中检查最近一次同步结果。'),
    'qdii': ('境外基金申购受限或限额未知', '请核对最新申购公告与剩余额度。'),
    'q1': ('暂存资金队列可恢复执行', '请复核申购限额及本期可执行金额。'),
}


def enabled():
    return os.getenv('PAM_EMAIL_ALERTS_ENABLED', '').lower() in ('true', '1', 'yes', 'on')


def service_state(name):
    return SourceRefreshState.objects.select_for_update().get_or_create(key='source:' + name,
        defaults=dict(scope='source', identifier=name, payload=initial_payload()))[0]


SERVICE_STAGES = frozenset({'CONNECT', 'AUTH', 'TIMEOUT', 'SMTP_FAILURE', 'VALIDATION',
                            'NO_SNAPSHOT', 'HEARTBEAT', 'NETWORK', 'EXCEPTION'})


def smtp_stage(exc):
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return 'AUTH'
    if isinstance(exc, TimeoutError):
        return 'TIMEOUT'
    if isinstance(exc, (ConnectionError, smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected)):
        return 'CONNECT'
    return 'SMTP_FAILURE'


@transaction.atomic
def record_service(name, outcome, now, *, succeeded=None, failure_stage=None):
    row = service_state(name)
    row.generation += 1
    if not isinstance(row.payload, dict):
        row.payload = initial_payload()
    if not isinstance(outcome, str) or outcome not in SERVICE_STAGES | {'OK'}:
        outcome = 'EXCEPTION'
    row.payload.pop('failure_stage', None)
    if outcome != 'OK' and isinstance(failure_stage, str) and failure_stage in SERVICE_STAGES:
        row.payload['failure_stage'] = failure_stage
    row.payload.update(last_attempt=now.isoformat(), error=outcome)
    if succeeded is None:
        succeeded = outcome == 'OK'
    if succeeded:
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


def safe_enqueue(rule, scope='', *, now=None):
    # The savepoint in enqueue isolates failures even during publication.
    try:
        return enqueue(rule, scope, now=now)
    except DatabaseError:
        logging.getLogger(__name__).warning('ALERT_ENQUEUE_FAILED')


notify = safe_enqueue


def _send(batch):
    sender = os.environ['PAM_SMTP_USER']
    message = EmailMessage()
    message['From'] = sender
    message['To'] = os.environ['PAM_ALERT_TO']
    # Scope suffixes are private routing identifiers. Never interpolate them into mail.
    lines = []
    for row in batch:
        rule = row.rule_key.partition(':')[0]
        title, action = RULES[rule]
        scope = '系统同步' if rule == 'fmsa' else '资产组合'
        day = row.created_at.astimezone(ZoneInfo('Asia/Shanghai')).date()
        lines.append(f'{day}（北京时间） · {scope}\n{title}。{action}')
    message['Subject'] = '资产管理 · 暂存资金每日提醒' if rule == 'q1' else '资产管理提醒 · ' + title
    message.set_content('\n\n'.join(dict.fromkeys(lines)))
    with smtplib.SMTP_SSL(os.getenv('PAM_SMTP_HOST', 'smtp.163.com'),
            int(os.getenv('PAM_SMTP_PORT', '465')), timeout=15, context=ssl.create_default_context()) as smtp:
        smtp.login(sender, os.environ['PAM_SMTP_PASS'])
        if smtp.send_message(message):
            raise RuntimeError('Delivery refused')


MAX_DELIVERIES = 32


def deliver_due(*, now=None):
    stats = dict(sent=0, retry=0, failed=0, oldest_due=None, claimed=0)
    if not enabled():
        return stats
    failure_stage = None
    while stats['claimed'] < MAX_DELIVERIES:
        with transaction.atomic():
            service_state('email_alerts')
            claimed_at = now or timezone.now()
            due = AlertDelivery.objects.select_for_update().filter(
                status__in=['PENDING', 'SENDING'], due_at__lte=claimed_at).order_by('due_at', 'pk')
            first = due.first()
            if not first:
                break
            if not stats['claimed']:
                stats['oldest_due'] = first.due_at.isoformat()
            batch = [first]
            if first.rule_key.startswith('q1:'):
                batch = list(due.filter(rule_key__startswith='q1:')[:MAX_DELIVERIES - stats['claimed']])
            # While SENDING the diagnostic field holds a transient ownership token.
            token = 'CLAIM:' + uuid4().hex
            rows = AlertDelivery.objects.filter(pk__in=[item.pk for item in batch])
            stats['claimed'] += rows.update(status='SENDING', due_at=claimed_at + timedelta(minutes=10),
                                            error=token, attempts=F('attempts') + 1)
        claimed = rows.filter(status='SENDING', error=token)
        try:
            _send(batch)
        except Exception as exc:
            failure_stage = smtp_stage(exc)
            with transaction.atomic():
                stats['failed'] += claimed.filter(attempts__gte=5).update(status='FAILED', error='SMTP_FAILURE')
                stats['retry'] += claimed.filter(attempts__lt=5).update(
                    status='PENDING', error='SMTP_FAILURE', due_at=(now or timezone.now()) + timedelta(minutes=10))
        else:
            stats['sent'] += claimed.update(status='SENT', sent_at=now or timezone.now(), error='')
    outcome = 'NETWORK' if stats['failed'] or stats['retry'] else 'OK'
    record_service('email_alerts', outcome, now or timezone.now(), succeeded=stats['sent'] > 0,
                   failure_stage=failure_stage)
    return stats
