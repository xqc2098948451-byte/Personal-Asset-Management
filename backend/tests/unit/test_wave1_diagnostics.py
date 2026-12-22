import httpx
import pytest

from pam.jobs import collection_diagnostics as diagnostics
from pam.market.collection_reports import BudgetUnavailable


@pytest.mark.parametrize('status, expected', [
    (302, 'HTTP_REDIRECT'), (403, 'HTTP_FORBIDDEN'), (412, 'HTTP_PRECONDITION_FAILED'),
    (429, 'HTTP_LIMIT'), (500, 'HTTP_SERVER'), (503, 'HTTP_SERVER'), (404, 'HTTP_STATUS'),
])
def test_http_error_metadata_is_bounded(monkeypatch, status, expected):
    events = []
    monkeypatch.setattr(diagnostics, 'enabled', lambda: True)
    monkeypatch.setattr(diagnostics, 'record', lambda *args, **fields: events.append((args, fields)))
    request = httpx.Request('GET', 'https://example.org/?token=secret')
    response = httpx.Response(status, request=request, content=b'private body')
    diagnostics.response_status(status)
    with pytest.raises(httpx.HTTPStatusError):
        with diagnostics.stage('receive'):
            response.raise_for_status()
    for args, fields in (events[0], events[-1]):
        assert args[1] == 'FAILED'
        assert fields['http_status'] == status and fields['code'] == expected
    assert 'secret' not in repr(events) and 'private' not in repr(events)


@pytest.mark.parametrize('error, expected', [
    (BudgetUnavailable('private'), 'BUDGET_DENIED'),
    (ValueError('EID_CATALOGUE_BACKOFF'), 'EID_CATALOGUE_BACKOFF'),
    (ValueError('EID_NOTICE_CATALOGUE_BACKOFF'), 'EID_NOTICE_CATALOGUE_BACKOFF'),
    (ValueError('PDF extraction timed out.'), 'PDF_TIMEOUT'),
    (ValueError('FUND_RETURN_PDF_TIMEOUT'), 'PDF_TIMEOUT'),
    (ValueError('EID_SUMMARY_PDF_UNAVAILABLE'), 'PDF_EXTRACTION_FAILED'),
    (ValueError('FUND_RETURN_PDF_TEXT_LIMIT'), 'PDF_LIMIT'),
    (ValueError('PDF text unavailable or exceeds bound.'), 'PDF_EXTRACTION_FAILED'),
    (ValueError('EID_CATALOGUE_BACKOFF secret'), 'UNCLASSIFIED'),
])
def test_known_errors_only(error, expected):
    assert diagnostics.error_code(error) == expected
    assert expected in diagnostics.CODES


def test_redirect_and_notice_backoff_survive_sanitized_trace(tmp_path):
    from datetime import datetime, timezone

    slot = datetime(2026, 11, 8, 10, tzinfo=timezone.utc)
    with diagnostics.collection_trace(tmp_path, 'fund-announcements', slot):
        with pytest.raises(ValueError):
            with diagnostics.stage('wire'):
                raise diagnostics.RedirectRejected('EID redirect rejected.', 307)
        diagnostics.source_result('017641', 'update', 'FAILED', 'EID_NOTICE_CATALOGUE_BACKOFF')
        diagnostics.source_result('017641', 'update', 'FAILED', 'EID_NOTICE_HTTP_412')
        diagnostics.source_result('017641', 'update', 'FAILED', 'EID_NOTICE_SECRET', http_status=123456)
    rows = diagnostics.read_events(tmp_path, slot.date(), failures=True)
    assert [(row['code'], row.get('http_status')) for row in rows] == [
        ('HTTP_REDIRECT', 307), ('EID_NOTICE_CATALOGUE_BACKOFF', None),
        ('EID_NOTICE_HTTP_412', 412), ('UNCLASSIFIED', None),
    ]
