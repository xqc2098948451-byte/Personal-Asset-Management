from tests.api.history_helpers import env, market_template, history_env, history_api, history_browser
from tests.history.test_amendments import prepared, fact_preview
from tests.history.test_reports import report


def test_category_before_pagination_and_effective_export(history_api, history_browser):
    from pam.history.amendments import commit_snapshot_amendment
    owner = history_api['owner'].pk
    monthly = prepared(history_api)
    half = report(history_api).report
    annual = report(history_api, report_kind='ANNUAL', report_start_period='2025-11').report
    preview = fact_preview(history_api, monthly)
    commit_snapshot_amendment(preview, owner_id=owner, token=preview.token)
    path = '/api/v1/history/?limit=1&category='
    for category, target in [('SNAPSHOT', monthly), ('SEMI_ANNUAL', half), ('ANNUAL', annual)]:
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as sql:
            body = history_browser.get(path + category).json()
        if category == 'SNAPSHOT':
            assert not any(name in row['sql'].lower() for row in sql
                           for name in ('historicalreport', 'reportamendment'))
        assert body['pagination']['count'] == 1
        assert body['data'][0]['artifact_id'] == str(target.pk)
    assert history_browser.get(path + 'REPORT').status_code == 400
    body = history_browser.get('/api/v1/export/?scope=snapshots').json()
    assert len(body['historical_reports']) == 2 and body['unit_notes']
    row, = body['monthly_snapshots']
    assert row['amendment_status'] == 'AMENDED' and row['amended_at']
    assert 'payload' not in row and 'cash_positions' not in body
