"""Owner-only projection of this exact ABC job attempt; never triggers collection."""
import os
from pathlib import Path
from django.conf import settings
from pam.jobs.models import JobRun
from .common import owner_get


def for_run(root,run):
    from pam.market.quote_diagnostics import read_diagnostic
    data=dict(run_id=str(run.pk)if run else None,attempt=run.attempt if run else None,
        scheduled_slot=run.scheduled_slot.isoformat()if run else None,
        query_date=None,checked_at=None,phase=None,update_state='UNKNOWN',outcome='UNKNOWN',
        reason='SOURCE05_NOT_OBSERVED',failure_category=None,failure_domain=None,
        request_sent=False,response_received=False,http_status=None,row_count=None,events=[])
    if not run or not run.attempt:return data
    try:
        row=read_diagnostic(root,str(run.pk),run.attempt)
        if row is None:return data
        if row['scheduled_slot']!=run.scheduled_slot.isoformat():raise ValueError('DIAGNOSTIC_SLOT')
        for key in('query_date','phase','update_state','outcome','reason','failure_category','failure_domain',
                    'request_sent','response_received','http_status','row_count','events'):
            data[key]=row[key]
        data['checked_at']=row['updated_at']
        if row['outcome']=='RUNNING'and run.status not in('RUNNING','QUEUED'):
            data.update(outcome='FAILED',reason='SOURCE05_INTERRUPTED',failure_category='UNKNOWN',failure_domain='LOCAL')
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        data.update(reason='SOURCE05_DIAGNOSTIC_INVALID')
    return data


@owner_get()
def diagnostic(owner_id,query):
    root=os.environ.get('PAM_DATA_ROOT')
    run=JobRun.objects.filter(definition__job_key='bond-quote-refresh').order_by('-scheduled_slot','-id').first()
    database = (settings.PAM_DB_PATH if getattr(settings, 'PAM_PG_PRODUCTION', False)
                else settings.DATABASES['default']['NAME'])
    if root is None or Path(database).resolve()!=Path(root).resolve()/'sqlite/pam-test.sqlite3':
        data=for_run(Path('.'),None);data['reason']='SOURCE05_DIAGNOSTIC_ROOT_UNAVAILABLE'
    else:data=for_run(root,run)
    return dict(schema_version='abc-quote-diagnostic-v1',data=data)
