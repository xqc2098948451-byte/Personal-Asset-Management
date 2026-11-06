"""Old good archives remain valid; newer audit rows cannot be silently omitted."""
from copy import deepcopy
from datetime import datetime,timezone
import sqlite3
import pytest
from django.db.migrations.loader import MigrationLoader
from pam.backup import split_contract as personal,split_all_sources_contract as contract
from pam.backup.split_market import _validate_projection
from pam.backup.restore import RestoreInvalid

AT=datetime(2026,11,6,1,tzinfo=timezone.utc).isoformat()
FEE=('market','0027_fund_fee_references')
DAILY=('market','0026_daily_market_references')
MAINLAND=('market','0028_mainland_daily_references')
PRODUCT=('market','0030_fund_product_summaries')
INTRADAY=('market','0029_intraday_references')

@pytest.fixture
def archive(strategy_disk):
 from pam.market.models import MarketState
 MarketState.objects.filter(pk=1).update(protection_complete=True,integrity_ok=True,migration_complete=True)
 with sqlite3.connect(strategy_disk)as db:
  pt=personal.projection(db);tables,vector,exceptions,projection=contract.select_projection(db,AT,pt)
 manifest=dict(schema_version=2,migrations=[list(x)for x in sorted(MigrationLoader(None).disk_migrations)],projection=projection,exceptions=exceptions,date_vector=vector,retention_state='PARTIAL_PROTECTED'if exceptions else'LATEST_ONLY')
 _validate_projection(manifest,tables,pt)
 return manifest,tables,pt

def remove_table(manifest,tables,table):
 del tables[table]
 for key in('source_counts','omitted_counts','source_table_hashes'):del manifest['projection'][key][table]

@pytest.mark.parametrize('prefix',['before_fee','before_daily','before_yield_runtime'])
def test_good_archive_does_not_require_future_audits(archive,prefix):
 manifest,tables,pt=deepcopy(archive)
 remove_table(manifest,tables,'market_intradayreferencesnapshot')
 for key in('market_intradayreferenceattempt','market_intradayreferenceresult'):del manifest['projection']['audit_only'][key]
 remove_table(manifest,tables,'market_fundfeesnapshot')
 for table in contract.PRODUCT_SUMMARY_TABLES:remove_table(manifest,tables,table)
 for key in('market_fundfeeattempt','market_fundfeeresult'):del manifest['projection']['audit_only'][key]
 remove={FEE,MAINLAND,INTRADAY,PRODUCT,('market','0031_collection_slots')}
 if prefix!='before_fee':
  remove.add(DAILY);remove_table(manifest,tables,'market_dailyreferencesnapshot')
  for key in('market_dailyreferenceattempt','market_dailyreferenceresult'):del manifest['projection']['audit_only'][key]
 if prefix=='before_yield_runtime':
  remove.add(('market','0025_yield_collection'))
  for key in contract.YIELD_RUNTIME_AUDIT:del manifest['projection']['audit_only'][key]
 manifest['migrations']=[r for r in manifest['migrations']if tuple(r)not in remove]
 _validate_projection(manifest,tables,pt)

def test_current_schema_cannot_omit_fee_audit_pair(archive):
 manifest,tables,pt=deepcopy(archive)
 for key in('market_fundfeeattempt','market_fundfeeresult'):del manifest['projection']['audit_only'][key]
 with pytest.raises(RestoreInvalid):_validate_projection(manifest,tables,pt)

@pytest.mark.parametrize('change',['omit_fee_attempt','extra_audit','fee_before_migration'])
def test_current_schema_audit_omission_extra_or_unearned_fee_schema_is_rejected(archive,change):
 manifest,tables,pt=deepcopy(archive)
 if change=='omit_fee_attempt':del manifest['projection']['audit_only']['market_fundfeeattempt']
 elif change=='extra_audit':manifest['projection']['audit_only']['unapproved_audit']={'count':0,'sha256':'a'*64}
 else:manifest['migrations']=[r for r in manifest['migrations']if tuple(r)not in(FEE,MAINLAND,PRODUCT)]
 with pytest.raises(RestoreInvalid):_validate_projection(manifest,tables,pt)
