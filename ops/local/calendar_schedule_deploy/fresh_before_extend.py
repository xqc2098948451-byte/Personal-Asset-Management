"""LOCAL ONLY: render a separate read-only host metadata collector; never executes it.

The rendered collector opens SQLite mode=ro/query_only and prints hashes, not
setting values. Running it later requires the separately authorized host read.
"""
import argparse
import ast
from pathlib import Path

BASE=Path('D:/Asset Manage/pam-dividend-live-repair-20261107/read_native_baseline.py')
EXTRA=r'''
out['disk_free_bytes']=__import__('shutil').disk_usage(root).free
out['historical_backup_state']={}
statements={
 'backup_backuplease':'SELECT id,record_id,CAST(active AS INTEGER),CAST(acquired_at AS TEXT) FROM backup_backuplease ORDER BY id',
 'backup_backuprecord':"SELECT id,status,copy_scope,started_at,finished_at,snapshot_at,package_name,manifest_sha256,encrypted_sha256,recipient_fingerprint,error_category,owner_id FROM backup_backuprecord WHERE status='RUNNING' ORDER BY id",
 'backup_restoretestrecord':"SELECT id,status,started_at,finished_at,error_category,integrity,backup_id,owner_id FROM backup_restoretestrecord WHERE status='RUNNING' ORDER BY id"}
keys=('fund-live-cny','calculation-closure-v1','daily-market-references-v2','fund-fee-references-v1','intraday-market-references-v1','fund-product-summaries-v1','independent-collection-v1','fund-return-comparison-v1','dividend-otc-nav-v1','dividend-report-deviation-v1','dividend-product-summaries-v1','official-calendars-v1')
with closing(sqlite3.connect('file:'+str(root/'data/sqlite/pam-test.sqlite3')+'?mode=ro',uri=True,timeout=3))as db:
 db.execute('PRAGMA query_only=ON')
 out['scope_settings']={}
 for key in keys:
  rows=db.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',(key,)).fetchall()
  if len(rows)!=1:raise RuntimeError('EXACT_STATIC_SCOPE_SETTING_REQUIRED')
  out['scope_settings'][key]=dict(version=rows[0][0],sha256=sha256(rows[0][1].encode()).hexdigest())
 for name,sql in statements.items():
  rows=db.execute(sql).fetchall()
  out['historical_backup_state'][name]=dict(sql=sql,rows_sha256=sha256(json.dumps(rows,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest(),row_count=len(rows))
 policy=root/'config/calendar-bound-collection-v2.json'
 out['schedule_extension']=dict(policy_file_absent=not policy.exists()and not policy.is_symlink(),policy_setting_absent=db.execute("SELECT 1 FROM jobs_systemsetting WHERE key='calendar-bound-collection-v2'").fetchone()is None,cursors=[],fee_progress={})
 for key in ('dividend-nav-refresh','dividend-fee-refresh','dividend-return-refresh'):
  rows=db.execute('SELECT id,enabled,config_version,CAST(next_slot AS TEXT),(SELECT MAX(scheduled_slot) FROM jobs_jobrun WHERE definition_id=d.id) FROM jobs_jobdefinition d WHERE job_key=?',(key,)).fetchall()
  if len(rows)!=1:raise RuntimeError('EXACT_EXISTING_CURSOR_REQUIRED')
  row=rows[0];out['schedule_extension']['cursors'].append(dict(job_key=key,id=row[0],enabled=row[1],config_version=row[2],next_slot=row[3],latest_run=row[4]))
 for key in ('fee-monthly-v2/fund-fees','fee-monthly-v2/dividend-fees'):
  row=db.execute('SELECT version,value FROM jobs_systemsetting WHERE key=?',(key,)).fetchone()
  out['schedule_extension']['fee_progress'][key]=dict(exists=row is not None,version=row[0]if row else None,sha256=sha256(row[1].encode()).hexdigest()if row else None)
out['config_hashes']={p.name:sha256(p.read_bytes()).hexdigest()for p in(root/'config').glob('*.json')if p.is_file()and not p.is_symlink()}
out['writes']=out['source_http']=0
print(json.dumps(out,sort_keys=True))
'''

def render():
 tree=ast.parse(BASE.read_bytes())
 matches=[ast.literal_eval(n.value)for n in tree.body if isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='SCRIPT'for t in n.targets)]
 if len(matches)!=1 or matches[0].count('print(json.dumps(out,sort_keys=True))')!=1:raise RuntimeError('BASE_COLLECTOR_EXACT_ANCHOR')
 result=matches[0].replace('print(json.dumps(out,sort_keys=True))',EXTRA)
 ast.parse(result);return result.encode()

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--render',action='store_true',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 if a.output.resolve().parent!=Path(__file__).resolve().parent or a.output.exists():raise RuntimeError('LOCAL_CREATE_ONLY_TOOLS_CHILD')
 with a.output.open('xb')as stream:stream.write(render())
 print('LOCAL_COLLECTOR_RENDERED_NO_HOST_ACTION')

if __name__=='__main__':main()
