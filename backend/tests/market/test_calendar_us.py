"""Offline official-source excerpts captured 2026-11-07; no network in tests."""
from datetime import date, datetime, timezone
import importlib.util
import json

import pytest
from tests.collector.test_retention_foundation import env, market_template

AT = datetime(2026, 11, 7, 8, tzinfo=timezone.utc)
NYSE_URL = 'https://www.nyse.com/trade/hours-calendars'
NASDAQ_URL = 'https://www.nasdaqtrader.com/Trader.aspx?id=Calendar'
NYSE_NOTICE_URL = 'https://www.nyse.com/api/notifications/public/summary/110000946590?systemId=1'
NASDAQ_NOTICE_URL = 'https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2024-87'

# Exact official table/paragraph excerpts; full responses and SHA256 sidecars
# are retained in the research evidence directory.
NYSE = '<h4>All NYSE markets observe U.S. holidays as listed below for 2026, 2027, and 2028.</h4><table class="table-data w-full table-fixed table-striped table-condensed table-border-rows"><thead><tr style="background-color:#71c5e3ff"><th>Holiday</th><th>2026</th><th>2027</th><th>2028</th></tr></thead><tbody><tr><th>New Year’s Day</th><td>Thursday, January 1</td><td>Friday, January 1</td><td>—*</td></tr><tr><th>Martin Luther King, Jr. Day</th><td>Monday, January 19</td><td>Monday, January 18</td><td>Monday, January 17</td></tr><tr><th>Washington\'s Birthday</th><td>Monday, February 16</td><td>Monday, February 15</td><td>Monday, February 21</td></tr><tr><th>Good Friday</th><td>Friday, April 3</td><td>Friday, March 26</td><td>Friday, April 14</td></tr><tr><th>Memorial Day</th><td>Monday, May 25</td><td>Monday, May 31</td><td>Monday, May 29</td></tr><tr><th>Juneteenth National Independence Day</th><td>Friday, June 19</td><td>Friday, June 18 (Juneteenth National Independence Day observed)</td><td>Monday, June 19</td></tr><tr><th>Independence Day</th><td>Friday, July 3 (Independence Day observed) </td><td>Monday, July 5 (Independence Day observed) </td><td>Tuesday, July 4**</td></tr><tr><th>Labor Day</th><td>Monday, September 7</td><td>Monday, September 6</td><td>Monday, September 4</td></tr><tr><th>Thanksgiving Day</th><td>Thursday, November 26***</td><td>Thursday, November 25***</td><td>Thursday, November 23*** </td></tr><tr><th>Christmas Day</th><td>Friday, December 25****</td><td>Friday, December 24 (Christmas Day observed)</td><td>Monday, December 25</td></tr></tbody></table><p class="print:orphans-3 print:widows-3 print:text-black mb-6 last:mb-0 text-xxs font-light leading-tight" data-type="disclaimer"><span>* Because the holiday falls on Saturday, January 1, 2028, no New Year’s Day holiday is observed.</span></p><p class="print:orphans-3 print:widows-3 print:text-black mb-6 last:mb-0 text-xxs font-light leading-tight" data-type="disclaimer"><span>** Each market will close early at 1:00 p.m. (1:15 p.m. for eligible options) on Monday, July 3, 2028. NYSE American Equities, NYSE Arca Equities, NYSE National, and NYSE Texas late trading sessions will close at 5:00 p.m. All times are Eastern Time.</span></p><p class="print:orphans-3 print:widows-3 print:text-black mb-6 last:mb-0 text-xxs font-light leading-tight" data-type="disclaimer"><span>*** Each market will close early at 1:00 p.m. (1:15 p.m. for eligible options) on Friday, November 27, 2026, Friday, November 26, 2027, and Friday, November 24, 2028 (the day after Thanksgiving). NYSE American Equities, NYSE Arca Equities, NYSE National, and NYSE Texas late trading sessions will close at 5:00 p.m. All times are Eastern Time.</span></p><p class="print:orphans-3 print:widows-3 print:text-black mb-6 last:mb-0 text-xxs font-light leading-tight" data-type="disclaimer"><span>**** Each market will close early at 1:00 p.m. (1:15 p.m. for eligible options) on Thursday, December 24, 2026. NYSE American Equities, NYSE Arca Equities, NYSE National, and NYSE Texas late trading sessions will close at 5:00 p.m. All times are Eastern Time.</span></p>'
NASDAQ = '<h1>U.S. Equity and Options Markets Holiday Schedule 2026</h1><table>\n<tr><th bgcolor="#165788">2026</th><th bgcolor="#165788">Holiday</th><th bgcolor="#165788">Status</th></tr><tbody>\n<tr><td>January 1, 2026</td><td>New Years Day (Observed)</td><td>Closed</td></tr>\n<tr><td>January 19, 2026</td><td>Martin Luther King, Jr. Day</td><td>Closed</td></tr>\n<tr><td>February 16, 2026</td><td>President\'s Day - U.S.</td><td>Closed</td></tr>\n<tr><td>April 3, 2026</td><td>Good Friday</td><td>Closed</td></tr>\n<tr><td>May 25, 2026</td><td>Memorial Day - U.S.</td><td>Closed</td></tr>\n<tr><td>June 19, 2026</td><td>Juneteenth Holiday (Observed)</td><td>Closed</td></tr>\n<tr><td>July 3, 2026</td><td>Independence Day - U.S. (Observed)</td><td>Closed</td></tr>\n<tr><td>September 7, 2026</td><td>Labor Day - U.S.</td><td>Closed</td></tr>\n<tr><td>November 26, 2026</td><td>Thanksgiving Day - U.S.</td><td>Closed</td></tr>\n<tr><td>November 27, 2026</td><td>Early Close* - U.S.</td><td>1:00 p.m.</td></tr>\n<tr><td>December 24, 2026</td><td>Early Close* - U.S.</td><td>1:00 p.m.</td></tr>\n<tr><td>December 25, 2026</td><td>Christmas Holiday - U.S.</td><td>Closed</td></tr>\n</tbody></table>'
NASDAQ_CLOSURE = '<div id="NewsHeader">\n<p><strong>Monday, December 30, 2024</strong></p>\n<h2>\n<strong>Equity Trader Alert\xa0#2024 - 86</strong>\n<br/>\n                U.S. Markets will be Closed for a National Day of Mourning for Former President Jimmy Carter\n        </h2>\n</div><div class="newscontentbox2">\n<p><span style="font-size: 9pt; font-family: Arial, sans-serif;">\n</span></p>\n<p><span style="letter-spacing: -0.2pt; font-size: 12px; font-family: Arial, sans-serif;">Nasdaq U.S. equities and options markets will be closed on Thursday, January 9, 2025, in observance of the passing of President Jimmy Carter.</span></p>\n</div>'
NASDAQ_SILENCE = '<div id="NewsHeader">\n<p><strong>Sunday, December 29, 2024</strong></p>\n<h2>\n<strong>Equity Trader Alert\xa0#2024 - 85</strong>\n<br/>\n                \tNasdaq to Hold a Moment of Silence for President Jimmy Carter\n        </h2>\n</div><div class="newscontentbox2">\n<p><font face="Arial, sans-serif" style="font-size: 9pt;">\n</font></p>\n<p><font face="Arial, sans-serif" style="letter-spacing: -0.2pt; font-size: 12px;">Nasdaq will observe a one-minute moment of silence at 9:20 a.m. Eastern Time (ET) on Monday, December 30th, 2024, in honor of Jimmy Carter, 39th President of the United States.</font></p>\n</div>'
NYSE_CARTER = '{"id": 110000946590, "publishedDate": 1735571187664, "subject": " The New York Stock Exchange Will Close Markets on January 9 to Honor the Passing of Former President Jimmy Carter on National Day of Mourning", "body": "<p class=\\"MsoNormal\\"><a name=\\"OLE_LINK5\\"></a>On Thursday, January 9, 2025, The New York Stock Exchange, NYSE American Equities, NYSE American Options, NYSE Arca Equities, NYSE Arca Options, NYSE Chicago and NYSE National will close in observance of the National Day of Mourning for former President Jimmy Carter.&nbsp; &nbsp;</p>\\r\\n<p class=\\"MsoNormal\\">President Carter, the 39<sup>th</sup>&nbsp;President of the United States, served from 1977 to 1981. He was also a graduate of the United States Naval Academy, a Navy veteran, served as the 76<sup>th</sup>&nbsp;Governor of Georgia, and founded the Carter Center, where he served for decades after his presidency advocating for democracy, public health and human rights. He passed away on Sunday, December 29, 2024, at the age of 100.</p>\\r\\n<p class=\\"MsoNormal\\">\\"Jimmy Carter, with humble roots as a farmer and family man, devoted his life to public service and defending our freedom,\\" said Lynn Martin, President of NYSE Group. \\"During his noteworthy post-presidential life, President Carter left an enduring legacy of humanitarianism. The NYSE will respectfully honor President Carter\'s lifetime of service to our nation by closing our markets on the National Day of Mourning.\\"</p>\\r\\n<p class=\\"MsoNormal\\">The flag of the United States displayed above the NYSE will fly at half-staff in honor of President Carter throughout the mourning period.</p>", "marketLinks": ["NYSE", "NYSE AMERICAN EQUITIES", "NYSE ARCA EQUITIES", "NYSE AMERICAN OPTIONS", "NYSE ARCA OPTIONS", "NYSE BONDS", "NYSE NATIONAL", "NYSE TEXAS"], "serviceLinks": ["Trading"], "severityLinks": [], "childNotifications": []}'
NYSE_PARTIAL = '{"id": 110000961142, "publishedDate": 1792765101692, "subject": "NYSE American Options - Technical Issue", "body": "<p>NYSE American Options is currently investigating a reported technical issue.&nbsp;</p>\\r\\n<p>Additional information will follow as soon as possible.&nbsp;&nbsp;</p>", "marketLinks": ["NYSE AMERICAN OPTIONS"], "serviceLinks": ["Trading"], "severityLinks": [{"severityId": 4, "severity": {"label": "Systems Affected"}}], "childNotifications": [{"publishedDate": 1793012502151, "subject": "NYSE American Options:  Technical Issue on October 23, 2026", "body": "<p><span style=\\"font-size: 12pt;\\">On October 23, 2026, certain NYSE American Options (the \\"Exchange\\") matching engines (each a \\"MENG\\") on two separate trading units (\\"TXN-4\\" (handling options series in 187 underlying symbols) and \\"TXN-6\\" (handling option series in 244 underlying symbols), together, the \\"Affected TXNs\\") became impaired due to excessive internal messaging and queues triggered by a software defect shortly after the 9:30 AM ET transition from the early to core trading session.&nbsp;</span><br /><span style=\\"font-size: 12pt;\\">&nbsp;</span><br /><span style=\\"font-size: 12pt;\\">The Exchange\'s initial efforts to terminate the impacted MENG processes in order to trigger an automated recovery, followed by efforts to suspend trading across the Affected TXNs, were both unsuccessful due to the impact of the growing queues. &nbsp;Inhibition of receipt of incoming orders and quotes in series on the Affected TXNs began to take effect at approximately 11:29 AM ET, but the queues continued to delay order and quote cancellation processing materially, causing the Exchange to determine not to resume trading on the Affected TXNs for the remainder of the day. All outstanding message queues on TXN-6 and TXN-4 were cleared by approximately 1:37 PM ET and 3:49 PM ET respectively, and order and quote cancellation completed.</span><br /><span style=\\"font-size: 12pt;\\">&nbsp;</span><br /><span style=\\"font-size: 12pt;\\">The Exchange has addressed the underlying software defect and trading will resume at 7:30 AM ET on Monday, October 26, 2026.</span></p>", "severityLinks": [{"severityId": 1, "severity": {"label": "Normal"}}]}, {"publishedDate": 1792786224325, "subject": "NYSE American Options: Technical Issue - Suspension of Trading in a Subset of Underlying Symbols Update", "body": "<p><span style=\\"font-size: 12pt;\\">Cancellation of all pending orders and quotes (including GTCs) on options series in underlying symbols trading on NYSE American Options TXN 4 has now been completed. Trading remains suspended in all underlying symbols on TXNs 4 and 6. </span></p>\\r\\n<p><span style=\\"font-size: 12pt;\\">All other systems are operating normally.&nbsp;</span></p>", "severityLinks": [{"severityId": 3, "severity": {"label": "Critical Issue"}}]}, {"publishedDate": 1792778693838, "subject": "NYSE American Options: Technical Issue - Suspension of Trading in a Subset of Underlying Symbols Update", "body": "<p><span style=\\"font-size: 12pt;\\">NYSE American Options continues to experience issues in all underlying symbols on TXNs 4 and 6, which will remain suspended for the remainder of the day. Cancellation of pending orders and quotes on TXN 4 remains in progress. </span></p>\\r\\n<p><span style=\\"font-size: 12pt;\\">Further information to follow.</span></p>", "severityLinks": [{"severityId": 3, "severity": {"label": "Critical Issue"}}]}, {"publishedDate": 1792777889185, "subject": "NYSE American Options: Technical Issue - Suspension of Trading in a Subset of Underlying Symbols Update", "body": "<p><span style=\\"font-size: 12pt;\\">NYSE American Options continues to experience issues in all underlying symbols on TXNs 4 and 6. All symbols have been suspended on TXNs 4 and 6. All open orders and quotes on TXN 6 have been canceled. Cancellation of pending orders and quotes on TXN 4 remains in progress. </span></p>\\r\\n<p><span style=\\"font-size: 12pt;\\">Further information to follow.</span></p>", "severityLinks": [{"severityId": 3, "severity": {"label": "Critical Issue"}}]}, {"publishedDate": 1792772059372, "subject": "NYSE American Options: Technical Issue - Suspension of Trading in a Subset of Underlying Symbols Update", "body": "<p><span style=\\"font-size: 12pt;\\">NYSE American Options continues to experience issues in all underlying symbols on TXNs 4 and 6. Suspension of trading (and cancellation of orders and quotes, including GTCs) in all symbols on the TXNs, after initial unsuccessful efforts, is still in process.<strong> </strong>A list of impacted symbols is available <a href=\\"https://www.ice.com/publicdocs/nyse/notifications/market-status/110000961142/AMXO%20TXN%204_6%20underlying.xlsx\\" target=\\"_blank\\" rel=\\"noopener\\">here</a>. </span></p>\\r\\n<p><span style=\\"font-size: 12pt;\\">Further information to follow.</span></p>", "severityLinks": [{"severityId": 3, "severity": {"label": "Critical Issue"}}]}, {"publishedDate": 1792769729825, "subject": "NYSE American Options: Technical Issue - Suspension of Trading in a Subset of Underlying Symbols Update", "body": "<p><span style=\\"font-size: 12pt;\\">NYSE American Options continues to experience issues in all underlying symbols on TXNs 4 and 6. A list of impacted symbols is available <a href=\\"https://www.ice.com/publicdocs/nyse/notifications/market-status/110000961142/AMXO%20TXN%204_6%20underlying.xlsx\\" target=\\"_blank\\" rel=\\"noopener\\">here.</a></span></p>\\r\\n<p><span style=\\"font-size: 12pt;\\">Further information to follow.</span></p>", "severityLinks": [{"severityId": 3, "severity": {"label": "Critical Issue"}}]}, {"publishedDate": 1792766499855, "subject": "NYSE American Options - Technical Issue - Suspension of Trading in a Subset of Underlying Symbols", "body": "<p>NYSE American Options has suspended trading in all underlying symbols on TXN 4 and 6.</p>\\r\\n<p>A list of impacted symbols is available <a href=\\"https://www.nyse.com/publicdocs/nyse/symbols/Symbol_Distribution.xlsx\\" target=\\"_blank\\" rel=\\"noopener\\">here</a>. Further information to follow.</p>", "severityLinks": [{"severityId": 3, "severity": {"label": "Critical Issue"}}]}]}'


def api():
    assert importlib.util.find_spec('pam.market.calendar_us') is not None, 'Official US calendar parser is missing'
    from pam.market import calendar_us
    return calendar_us


def test_nyse_official_matrix_covers_2027_without_inventing_christmas_early_close():
    rows = api().parse_us('nyse', NYSE_URL, NYSE.encode(), AT)
    row = next(x for x in rows if x['year'] == 2027)
    assert row == dict(calendar_id='us_nyse', year=2027, timezone='America/New_York',
        kind='ANNUAL', published_on=None, complete=True, coverage_start='2027-01-01',
        coverage_end='2027-12-31', closed_dates=['2027-01-01', '2027-01-18',
        '2027-02-15', '2027-03-26', '2027-05-31', '2027-06-18', '2027-07-05',
        '2027-09-06', '2027-11-25', '2027-12-24'], open_dates=[],
        early_closes={'2027-11-26': '13:00'})
    row2026 = next(x for x in rows if x['year'] == 2026)
    assert row2026['early_closes'] == {'2026-11-27': '13:00', '2026-12-24': '13:00'}


def test_nasdaq_actual_table_is_2026_only_and_half_days_remain_trading_days():
    rows = api().parse_us('nasdaq', NASDAQ_URL, NASDAQ.encode(), AT)
    assert len(rows) == 1
    row = rows[0]
    assert row['calendar_id'] == 'us_nasdaq' and row['year'] == 2026
    assert len(row['closed_dates']) == 10 and row['complete'] is True
    assert row['early_closes'] == {'2026-11-27': '13:00', '2026-12-24': '13:00'}
    assert '2026-12-24' not in row['closed_dates']
    assert row['published_on'] is None


@pytest.mark.parametrize('body', [
    NYSE.replace("<th>Christmas Day</th>", "<th>Unknown Day</th>"),
    NYSE.replace('Friday, March 26', 'Thursday, March 26'),
    NYSE.replace('Each market will close early at 1:00 p.m.', 'Each market may close early at 1:00 p.m.'),
])
def test_nyse_incomplete_or_changed_schema_cannot_activate_a_complete_2027_year(body):
    rows = api().parse_us('nyse', NYSE_URL, body.encode(), AT)
    assert not any(x['year'] == 2027 for x in rows)


def test_source_identity_does_not_relabel_nyse_data_as_nasdaq():
    assert api().parse_us('nasdaq', NYSE_URL, NYSE.encode(), AT) == []
    assert api().parse_us('nyse', 'https://evil.example/trade/hours-calendars', NYSE.encode(), AT) == []


@pytest.mark.parametrize('title_date', ['', ' on January 9, 2025'])
def test_nasdaq_actual_carter_notice_binds_real_publication_and_only_explicit_closure(title_date):
    body = NASDAQ_CLOSURE.replace('Former President Jimmy Carter', 'Former President Jimmy Carter' + title_date)
    rows = api().parse_us('nasdaq', NASDAQ_NOTICE_URL, body.encode(), AT)
    assert rows == [dict(calendar_id='us_nasdaq', year=2025, timezone='America/New_York',
        kind='NOTICE', published_on='2024-12-30', complete=False, coverage_start=None,
        coverage_end=None, closed_dates=['2025-01-09'], open_dates=[], early_closes={})]


def test_actual_moment_of_silence_is_not_a_market_closure():
    assert api().parse_us('nasdaq', NASDAQ_NOTICE_URL, NASDAQ_SILENCE.encode(), AT) == []


def test_nyse_actual_json_carter_notice_and_partial_options_incident_are_distinct():
    row = api().parse_us('nyse', NYSE_NOTICE_URL, NYSE_CARTER.encode(), AT)[0]
    assert row['closed_dates'] == ['2025-01-09']
    assert row['published_on'] == '2024-12-30' and row['complete'] is False
    assert api().parse_us('nyse', NYSE_NOTICE_URL, NYSE_PARTIAL.encode(), AT) == []


def test_nyse_updates_apply_reopen_and_early_close_only_to_explicit_local_dates():
    notice = json.loads(NYSE_CARTER)
    notice['body'] = '<p>NYSE will close early at 1:00 p.m. ET on Friday, November 27, 2026.</p>'
    notice['childNotifications'] = [dict(publishedDate=1793995508745,
        subject='NYSE reopening', body='<p>NYSE will resume trading on Monday, November 30, 2026.</p>')]
    rows = api().parse_us('nyse', NYSE_NOTICE_URL, json.dumps(notice).encode(), AT)
    assert any(x['early_closes'] == {'2026-11-27': '13:00'} for x in rows)
    assert any(x['open_dates'] == ['2026-11-30'] for x in rows)
    assert all(x['coverage_start'] is None and x['coverage_end'] is None for x in rows)


def _nyse_holiday_notice(detail):
    notice = dict(id=110000961732, marketLinks=['NYSE', 'NYSE Bonds'],
        subject='NYSE Exchanges to Close in Observance of Thanksgiving Holiday',
        publishedDate=1794585436061, childNotifications=[],
        body='<p>In observance of Thanksgiving, the New York Stock Exchange, '
             'NYSE American Equities, NYSE Arca Options, and NYSE Bonds markets '
             'will be closed on November 26, 2026, and will operate on a shortened '
             f'trading schedule on November 27, 2026.</p><p>{detail}</p>')
    url = NYSE_NOTICE_URL.replace('110000946590', str(notice['id']))
    return api().parse_us('nyse', url, json.dumps(notice).encode(),
                          datetime(2026, 11, 14, tzinfo=timezone.utc))


def test_nyse_holiday_notice_keeps_regular_close_distinct_from_options_and_late_session():
    rows = _nyse_holiday_notice(
        'On November 27, 2026, regular trading sessions will close for all markets '
        'at 1:00 p.m. (1:15 p.m. for eligible options) Eastern Time (ET). '
        'NYSE Arca Equities late trading will close at 5:00 p.m.')
    assert len(rows) == 1
    assert rows[0]['closed_dates'] == ['2026-11-26']
    assert rows[0]['early_closes'] == {'2026-11-27': '13:00'}
    assert rows[0]['complete'] is False


@pytest.mark.parametrize('detail', [
    'On November 28, 2026, regular trading sessions will close for all markets at 1:00 p.m. ET.',
    'On November 27, 2026, regular trading sessions will close for all markets at 1:00 p.m. UTC.',
    'On November 27, 2026, regular trading sessions will close for all markets at 1:00 p.m. ET if needed.',
    'On November 27, 2026, regular trading sessions will close for options markets at 1:15 p.m. ET.',
    'On November 27, 2026, regular trading sessions will close for all markets at 5:00 p.m. ET.',
])
def test_nyse_holiday_notice_requires_unambiguous_regular_close_for_matching_date(detail):
    assert _nyse_holiday_notice(detail) == []


@pytest.mark.parametrize('body', [
    '<p>NYSE will be closed on November 27.</p>',
    '<p>NYSE will suspend trading in symbols ABC and DEF on Friday, November 27, 2026.</p>',
    '<p>NYSE may be closed on Friday, November 27, 2026.</p>',
    '<p>NYSE Arca Options will be closed on Friday, November 27, 2026.</p>',
])
def test_unclear_year_or_partial_market_or_conditional_notice_is_rejected(body):
    notice = json.loads(NYSE_CARTER)
    notice['body'] = body
    assert api().parse_us('nyse', NYSE_NOTICE_URL, json.dumps(notice).encode(), AT) == []


def test_notice_future_publication_or_missing_date_is_rejected():
    assert api().parse_us('nasdaq', NASDAQ_NOTICE_URL,
        NASDAQ_CLOSURE.replace('December 30, 2024', 'December 30, 2027').encode(), AT) == []
    assert api().parse_us('nasdaq', NASDAQ_NOTICE_URL,
        NASDAQ_CLOSURE.replace('Monday, December 30, 2024', '').encode(), AT) == []


def test_nyse_discovery_extracts_official_details_from_both_notification_systems():
    url = 'https://www.nyse.com/api/notifications/public/system/1/summaries/filter?pageSize=20&pageNumber=0'
    captured = datetime(2025, 1, 9, 12, tzinfo=timezone.utc)
    assert api().discover_us('nyse', url, ('{"data":[' + NYSE_CARTER + ']}').encode(), captured) == [
        {'url': NYSE_NOTICE_URL, 'kind': 'NOTICE'}]


def test_nasdaq_rss_discovery_restricts_destination_and_requires_related_title():
    rss = b'<rss version="2.0"><channel><item><title>U.S. Markets will be Closed for a National Day of Mourning</title><pubDate>Mon, 30 Dec 2024 20:00:00 GMT</pubDate><link>http://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2024-87</link></item><item><title>Markets closed</title><pubDate>Mon, 30 Dec 2024 20:00:00 GMT</pubDate><link>https://evil.example/TraderNews.aspx?id=ETA2024-87</link></item><item><title>New ETF</title><pubDate>Mon, 30 Dec 2024 20:00:00 GMT</pubDate><link>https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2024-88</link></item></channel></rss>'
    captured = datetime(2025, 1, 9, 12, tzinfo=timezone.utc)
    rows = api().discover_us('nasdaq', 'https://www.nasdaqtrader.com/rss.aspx?feed=currentheadlines&amp;categorylist=2,6,7', rss, captured)
    assert rows == [{'url': NASDAQ_NOTICE_URL, 'kind': 'NOTICE'}]


def test_nasdaq_generic_headline_keeps_calendar_change_or_mismatched_original_unresolved():
    url = 'https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2026-60'
    article = ('<div id="HTA2"><div id="NewsHeader">November 5, 2026'
               '<h2>Equity Trader Alert #2026 - 60 Market Operations Update</h2></div>'
               '<div id="MainContainer">{}</div></div>')
    routine = article.format('Reports are now available in a new export format.').encode()
    change = article.format('The Nasdaq Stock Market will be closed on November 9, 2026.').encode()
    mixed = article.format('The Nasdaq Stock Market will be closed on November 9, 2026. '
                           'Changes for certain symbols are described below.').encode()
    early = article.format('All Nasdaq cash equities will stop trading at 1:00 p.m. ET.').encode()
    classifier = api().is_nasdaq_irrelevant_notice
    assert classifier(url, routine, AT)
    assert not classifier(url, change, AT)
    assert not classifier(url, mixed, AT)
    assert not classifier(url, early, AT)
    assert not classifier(url.replace('60', '61'), routine, AT)


def test_html_script_payload_and_empty_or_oversized_body_never_create_calendars():
    assert api().parse_us('nyse', NYSE_URL, b'<script>' + NYSE.encode() + b'</script>', AT) == []
    assert api().parse_us('nyse', NYSE_URL, b'', AT) == []
    assert api().parse_us('nyse', NYSE_URL, b'x' * (2 * 1024 * 1024 + 1), AT) == []


def test_omitted_new_year_requires_the_footnote_to_name_that_exact_year():
    changed = NYSE.replace('<td>Friday, January 1</td>', '<td>\u2014*</td>')
    assert not any(row['year'] == 2027 for row in api().parse_us('nyse', NYSE_URL, changed.encode(), AT))


@pytest.mark.parametrize('body', [
    '<p>NYSE will be open on Friday, November 27, 2026, but Nasdaq will be closed.</p>',
    '<p>The NYSE building will close on Friday, November 27, 2026.</p>',
    '<p>It is not true that NYSE will close early at 1:00 p.m. ET on Friday, November 27, 2026.</p>',
])
def test_notice_action_must_belong_to_the_equity_market_subject(body):
    notice = json.loads(NYSE_CARTER)
    notice['body'] = body
    assert api().parse_us('nyse', NYSE_NOTICE_URL, json.dumps(notice).encode(), AT) == []


def test_another_markets_early_close_cannot_replace_nyse_reopening_action():
    notice = json.loads(NYSE_CARTER)
    notice['body'] = '<p>NYSE will resume trading on Friday, November 27, 2026, while Nasdaq will close early at 1:00 p.m. ET.</p>'
    rows = api().parse_us('nyse', NYSE_NOTICE_URL, json.dumps(notice).encode(), AT)
    assert rows[0]['open_dates'] == ['2026-11-27']
    assert rows[0]['early_closes'] == {}


# Official CIFM XML and the exact extracted text from the two retained PDFs.
CIFM_XML = '<?xml version="1.0" encoding="UTF-8"?>\n<comment>\n  <pageCount>12</pageCount>\n  <recordCount>113</recordCount>\n  <items>\n    \n      <item time="2026.01.09" url="https://www.cifm.com/fund/017641/announce/202601/P020260108660207486120.pdf" title="摩根标普500指数型发起式证券投资基金(QDII)2026年境外主要市场节假日暂停申购、赎回、定期定额投资及转换转入业务的公告" sort="">\n       <![CDATA[摩根标普500指数型发起式证券投资基金(QDII)2026年...]]></item>\n    \n      <item time="2026.10.27" url="https://www.cifm.com/fund/017641/announce/202610/P020261027346728557369.pdf" title="摩根标普500指数型发起式证券投资基金(QDII)2026年第3季度报告" sort="">\n       <![CDATA[摩根标普500指数型发起式证券投资基金(QDII)2026年...]]></item>\n    \n      <item time="2026.08.31" url="https://www.cifm.com/fund/017641/announce/202608/t20260831_191461.html" title="摩根标普500指数型发起式证券投资基金(QDII)2026年中期报告" sort="">\n       <![CDATA[摩根标普500指数型发起式证券投资基金(QDII)2026年...]]></item>\n    \n      <item time="2026.08.03" url="https://www.cifm.com/fund/017641/announce/202608/P020260803297328801619.pdf" title="关于新增上海浦东发展银行股份有限公司为摩根标普500指数型发起式证券投资基金(QDII)人民币份额代销机构的公告" sort="">\n       <![CDATA[关于新增上海浦东发展银行股份有限公司为摩根标普5...]]></item>\n    \n      <item time="2026.07.24" url="https://www.cifm.com/fund/017641/announce/202607/P020260724555676027312.pdf" title="摩根标普500指数型发起式证券投资基金(QDII)调整大额申购、定期定额投资及转换转入业务限制金额的公告" sort="">\n       <![CDATA[摩根标普500指数型发起式证券投资基金(QDII)调整大...]]></item>\n    \n      <item time="2026.07.21" url="https://www.cifm.com/fund/017641/announce/202607/t20260721_190445.html" title="摩根标普500指数型发起式证券投资基金(QDII)2026年第2季度报告" sort="">\n       <![CDATA[摩根标普500指数型发起式证券投资基金(QDII)2026年...]]></item>\n    \n      <item time="2026.07.09" url="https://www.cifm.com/fund/017641/announce/202607/P020260709541269153267.pdf" title="摩根标普500指数型发起式证券投资基金(QDII)调整直销渠道大额申购、定期定额投资及转换转入业务限制金额的公告" sort="">\n       <![CDATA[摩根标普500指数型发起式证券投资基金(QDII)调整直...]]></item>\n    \n      <item time="2026.06.04" url="https://www.cifm.com/fund/017641/announce/202606/P020260604541156906856.pdf" title="摩根标普500指数型发起式证券投资基金(QDII)调整申购、定期定额投资及转换转入业务限制金额的公告" sort="">\n       <![CDATA[摩根标普500指数型发起式证券投资基金(QDII)调整申...]]></item>\n    \n      <item time="2026.04.22" url="https://www.cifm.com/fund/017641/announce/202604/t20260422_189318.html" title="摩根标普500指数型发起式证券投资基金(QDII)2026年第1季度报告" sort="">\n       <![CDATA[摩根标普500指数型发起式证券投资基金(QDII)2026年...]]></item>\n    \n      <item time="2026.04.14" url="https://www.cifm.com/aboutus/xxpl/202604/P020260414303410790812.pdf" title="关于新增北京银行股份有限公司为摩根基金管理（中国）有限公司旗下部分基金代销机构的公告" sort="">\n       <![CDATA[关于新增北京银行股份有限公司为摩根基金管理（中...]]></item>\n    \n  </items>\n</comment>'
CIFM_017641_TEXT = '   摩根标普500指数型发起式证券投资基金(QDII)2026年境外主要市场\n      节假日暂停申购、赎回、定期定额投资及转换转入业务的公告\n\n\n  根据《摩根标普 500指数型发起式证券投资基金(QDII)基金合同》     及《摩根标普 500指\n\n数型发起式证券投资基金(QDII)招募说明书》的有关规定，摩根标普 500指数型发起式证券\n\n投资基金(QDII) （以下简称“本基金”，人民币A：017641； 人民币C：019305；美钞：017642；\n\n美汇：    017643）  办理申购、赎回、定期定额投资及转换转入等业务的开放日  为上海证券交易\n\n所、深圳证券交易所、本基金投资的主要境外市场以及相关期货交易所同时开放交易的工作\n\n日，但基金管理人根据法律法规、中国证监会的要求或基金合同的规定公告暂停申购、赎回\n\n时除外。\n\n  为了保障基金平稳运作，维护基金份额持有人利益，摩根基金管理（中国）有限公司（以\n\n下简称“本公司”）决定对处于上海证券交易所和深圳证券交易所交易日的下列 2026年境外\n\n主要市场节假日暂停本基金的    申购、赎回、定期定额投资及转换转入业务，并自下列节假日\n\n的下一开放日恢复本基金的上述业务，届时不再另行公告。\n\n          境外主要市场                     日期\n\n                                 2026年1月19日\n\n                                 2026年4月3日\n\n                                 2026年5月25日\n\n             美国                  2026年7月3日\n\n                                 2026年9月7日\n\n                                 2026年11 月26 日\n\n                                 2026年12月25 日\n\n  注：\n\n  1、若境外主要市场节假日安排发生变化，本基金管理人将进行相应调整并公告。若境\n\n外主要市场状况发生变化，或将来根据法律法规和基金合同的约定需要调整上述安排的，本\n\n基金管理人将另行调整并公告。\n\n  2、如本基金因其他原因暂停申购、赎回、定期定额投资及转换转入业务 或有其他交易\n\n状态限制的，具体业务办理以相关公告为准。\n\n  投资者可登录本公司网站(am.jpmorgan.com/cn)或拨打客户服务电话  400-   889-   4888 咨\n\x0c\n询相关信息。\n\n  风险提示：\n\n  本基金管理人承诺以诚实信用、勤勉尽责的原则管理和运用基金财产，但不保证基金一\n\n定盈利，也不保证最低收益。基金的过往业绩并不代表其将来表现，基金管理人所管理的其\n\n他基金的业绩并不构成对本基金业绩表现的保证。投资有风险，敬请投资者认真阅读本基金\n\n的基金合同、招募说明书、基金产品资料概要等相关法律文件，并选择适合自身风险承受能\n\n力的投资品种进行投资。\n\n\n\n  特此公告。\n\n                                 摩根基金管理（中国）有限公司\n\n                                        2026   年1月9日\n\n\n\x0c\n'
CIFM_019172_TEXT = '  摩根纳斯达克100指数型发起式证券投资基金(QDII)2026年境外主要市场\n      节假日暂停申购、赎回、定期定额投资及转换转入业务的公告\n\n\n  根据《摩根纳斯达克 100指数型发起式证券投资基金(QDII)基金合同》    及《摩根纳斯达\n\n克100指数型发起式证券投资基金(QDII)  招募说明书》的有关规定，摩根纳斯达克100 指数\n\n型发起式证券投资基金(QDII)  （以下简称“本基金”，人民币 A：019172；人民币C： 019173   ；\n\n美元 A：019174    ；美元   C： 019175     ）办理  申购、赎回、定期定额投资及转换转入等业务的开\n\n放日为    上海证券交易所、深圳证券交易所、本基金投资的主要境外市场以及相关期货交易所\n\n同时开放交易的工作日，  但基金管理人根据法律法规、中国证监会的要求或基金合同的规定\n\n公告暂停申购、赎回时除外。\n\n  为了保障基金平稳运作，维护基金份额持有人利益，摩根基金管理（中国）有限公司（以\n\n下简称“本公司”）决定对处于上海证券交易所和深圳证券交易所交易日的下列 2026年境外\n\n主要市场节假日暂停本基金的    申购、赎回、定期定额投资及转换转入业务，并自下列节假日\n\n的下一开放日恢复本基金的上述业务，届时不再另行公告。\n\n          境外主要市场                     日期\n\n                                 2026年1月19日\n\n                                  2026年4月3日\n\n                                 2026年5月25日\n\n             美国                   2026年7月3日\n\n                                  2026年9月7日\n\n                                 2026年11 月26 日\n\n                                 2026年12 月25日\n\n  注：\n\n  1、若境外主要市场节假日安排发生变化，本基金管理人将进行相应调整并公告。若境\n\n外主要市场状况发生变化，或将来根据法律法规和基金合同的约定需要调整上述安排的，本\n\n基金管理人将另行调整并公告。\n\n  2、如本基金因其他原因暂停申购、赎回、定期定额投资及转换转入业务 或有其他交易\n\n状态限制的，具体业务办理以相关公告为准。\n\n  投资者可登录本公司网站(am.jpmorgan.com/cn)或拨打客户服务电话  400-   889-   4888 咨\n\x0c\n询相关信息。\n\n  风险提示：\n\n  本基金管理人承诺以诚实信用、勤勉尽责的原则管理和运用基金财产，但不保证基金一\n\n定盈利，也不保证最低收益。基金的过往业绩并不代表其将来表现，基金管理人所管理的其\n\n他基金的业绩并不构成对本基金业绩表现的保证。投资有风险，敬请投资者认真阅读本基金\n\n的基金合同、招募说明书、基金产品资料概要等相关法律文件，并选择适合自身风险承受能\n\n力的投资品种进行投资。\n\n\n\n  特此公告。\n\n                                 摩根基金管理（中国）有限公司\n\n                                        2026   年1月9日\n\n\n\x0c\n'


def test_cifm_official_xml_discovers_the_pinned_annual_pdf_without_purchase_limits():
    url = 'https://www.cifm.com/fund/017641/announce/data_2723.xml'
    assert api().discover_us('cifm', url, CIFM_XML.encode(), AT) == [dict(
        url='https://www.cifm.com/fund/017641/announce/202601/P020260108660207486120.pdf', kind='ANNUAL')]


@pytest.mark.parametrize('code,text', [('017641', CIFM_017641_TEXT), ('019172', CIFM_019172_TEXT)])
def test_cifm_annual_uses_pdf_body_publication_not_filename_upload_date(code, text):
    rows = api().parse_us('cifm', f'https://www.cifm.com/fund/{code}/announce/202601/t20260109_123456.html',
        ('<div class="TRS_Editor"><pre>' + text + '</pre></div>').encode(), AT)
    assert rows == [dict(calendar_id=f'fund_{code}_extra_closures', year=2026, timezone='Asia/Shanghai',
        kind='ANNUAL', published_on='2026-01-09', complete=True, coverage_start='2026-01-01',
        coverage_end='2026-12-31', closed_dates=['2026-01-19', '2026-04-03', '2026-05-25',
        '2026-07-03', '2026-09-07', '2026-11-26', '2026-12-25'], open_dates=[], early_closes={})]


def cifm_notice(body, *, code='017641'):
    text = '摩根标普500指数型发起式证券投资基金(QDII)暂停、恢复申购、赎回、定期定额投资及转换转入业务的公告。本基金人民币A:017641。' + body + '特此公告。摩根基金管理（中国）有限公司2026年11月7日'
    url = f'https://www.cifm.com/fund/{code}/announce/202611/t20261107_123456.html'
    return api().parse_us('cifm', url, ('<div class="TRS_Editor">' + text + '</div>').encode(), AT)


def test_cifm_finite_holiday_closure_and_explicit_full_resumption_are_dated_patches():
    rows = cifm_notice('决定于2026年11月26日暂停本基金的申购、赎回、定期定额投资及转换转入业务，并自上述节假日的下一开放日恢复本基金的上述业务。')
    assert rows[0]['kind'] == 'NOTICE' and rows[0]['complete'] is False
    assert rows[0]['closed_dates'] == ['2026-11-26'] and rows[0]['coverage_start'] is None
    rows = cifm_notice('自2026年11月27日起恢复本基金的申购、赎回、定期定额投资及转换转入业务。')
    assert rows[0]['open_dates'] == ['2026-11-27'] and rows[0]['closed_dates'] == []


@pytest.mark.parametrize('body', [
    '自2026年11月26日起暂停本基金的大额申购、定期定额投资及转换转入业务，赎回正常。',
    '自2026年11月26日起暂停本基金的申购、赎回、定期定额投资及转换转入业务，恢复时间另行公告。',
    '决定于2026年11月26日暂停本基金的部分销售渠道申购、赎回、定期定额投资及转换转入业务。',
])
def test_cifm_limits_partial_channels_and_open_ended_suspensions_never_become_calendar_days(body):
    assert cifm_notice(body) == []


def test_cifm_exact_fund_binding_cannot_apply_017641_document_to_019172():
    assert cifm_notice('决定于2026年11月26日暂停本基金的申购、赎回、定期定额投资及转换转入业务，并自上述节假日的下一开放日恢复本基金的上述业务。', code='019172') == []


def test_cifm_publication_day_uses_shanghai_even_before_the_us_date_rolls_over():
    observed = datetime(2026, 1, 8, 17, tzinfo=timezone.utc)
    url = 'https://www.cifm.com/fund/017641/announce/202601/t20260109_123456.html'
    body = ('<div class="TRS_Editor">' + CIFM_017641_TEXT + '</div>').encode()
    assert api().parse_us('cifm', url, body, observed)[0]['published_on'] == '2026-01-09'


@pytest.mark.parametrize('publication,title', [
    ('Fri, 01 Nov 2024 20:00:00 GMT', 'U.S. Markets will be Closed'),
    ('Sun, 08 Nov 2026 20:00:00 GMT', 'U.S. Markets will be Closed'),
    ('', 'U.S. Markets will be Closed'),
    ('Fri, 06 Nov 2026 20:00:00 GMT', 'U.S. Holiday Schedule 2024'),
])
def test_rss_stale_missing_future_or_explicitly_old_calendar_year_does_not_obstruct_current_calendar(publication, title):
    rss = ('<rss><channel><item><title>' + title + '</title><pubDate>' + publication
        + '</pubDate><link>https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2026-60</link></item></channel></rss>').encode()
    url = 'https://www.nasdaqtrader.com/rss.aspx?feed=currentheadlines&amp;categorylist=2,6,7'
    assert api().discover_us('nasdaq', url, rss, AT) == []


def test_old_nyse_notice_is_not_rediscovered_but_a_recent_child_update_is():
    url = 'https://www.nyse.com/api/notifications/public/system/1/summaries/filter?pageSize=20&pageNumber=0'
    notice = json.loads(NYSE_CARTER)
    assert api().discover_us('nyse', url, json.dumps({'data': [notice]}).encode(), AT) == []
    notice['childNotifications'] = [dict(publishedDate=1793995508745,
        subject='NYSE Markets will Reopen', body='<p>NYSE will reopen on Monday, November 9, 2026.</p>')]
    assert api().discover_us('nyse', url, json.dumps({'data': [notice]}).encode(), AT) == [
        {'url': NYSE_NOTICE_URL, 'kind': 'NOTICE'}]


def test_cifm_xml_entries_older_than_400_days_do_not_republish_stale_rules():
    body = CIFM_XML.replace('time="2026.01.09"', 'time="2025.01.09"').encode()
    assert api().discover_us('cifm', 'https://www.cifm.com/fund/017641/announce/data_2723.xml', body, AT) == []


@pytest.mark.parametrize('statement', [
    'NYSE will close early on Friday, November 27, 2026 at 1:00 p.m. ET.',
    'NYSE will close at 1:00 p.m. ET on Friday, November 27, 2026.',
])
def test_unsupported_shortened_session_grammar_never_turns_into_full_day_closure(statement):
    notice = json.loads(NYSE_CARTER)
    notice['body'] = '<p>' + statement + '</p>'
    rows = api().parse_us('nyse', NYSE_NOTICE_URL, json.dumps(notice).encode(), AT)
    assert not any(row['closed_dates'] for row in rows)


def test_real_annual_dispatcher_archives_and_replays_into_2027_store_revision(env):
    from pam.market import calendar_sources, calendar_store
    body = NYSE.encode()
    values = calendar_sources.parse_document('nyse', NYSE_URL, body, at=AT)
    document = calendar_store.archive_document('nyse', NYSE_URL, body, AT,
        env['store'], lambda: None, {'calendar': values})
    payload = calendar_store.make_payload('us_nyse', 2027, [document])
    revision = calendar_store.publish_revision('us_nyse', 2027, payload, AT,
        lambda: None, store=env['store'])
    assert revision.payload['closed_dates'][-1] == '2027-12-24'
    assert revision.payload['early_closes'] == {'2027-11-26': '13:00'}
    assert env['store'].read(document.body_id) == body
    assert calendar_store.latest_revision('us_nyse', 2027, AT).pk == revision.pk


# Actual 2026-11-07 feed records: subset venues and operational rollout files.
NYSE_NON_TARGET = '{"data": [{"id": 110000961548, "publishedDate": 1793971844815, "subject": "NYSE American Equities - Trading Resumption in TOPS", "body": "<p><span style=\\"font-size: 12pt;\\">NYSE American Equities will resume trading in the following symbol at the time specified below:</span></p>\\r\\n<p><span style=\\"font-size: 12pt;\\">Trading will resume: 09:00 ET</span></p>\\r\\n<p><span style=\\"font-size: 12pt;\\">TOPS - TOP Ships Inc.</span></p>", "marketLinks": ["NYSE REGULATORY HALTS"], "serviceLinks": ["Trading"], "severityLinks": [], "childNotifications": []}, {"id": 110000961546, "publishedDate": 1793971583419, "subject": "NYSE Arca Equities - Trading Resumption in IGGY", "body": "<p><span style=\\"font-size: 12pt;\\">NYSE Arca Equities will resume trading in the following symbol at the time specified below:</span></p>\\r\\n<p><span style=\\"font-size: 12pt;\\">Trading will resume: 09:00 ET</span></p>\\r\\n<p><span style=\\"font-size: 12pt;\\">IGGY - AB International Growth ETF</span></p>", "marketLinks": ["NYSE ARCA EQUITIES"], "serviceLinks": ["Trading"], "severityLinks": [], "childNotifications": []}, {"id": 110000961504, "publishedDate": 1793885815031, "subject": "NYSE Bonds - Traded Bonds - Trading To Be Suspended on 11/05/2026", "body": "<p><strong>Traded Bonds - Trading to be Suspended on Thursday, November 5, 2026</strong></p>\\r\\n<p>The following Traded bonds will be suspended from trading prior to the open on <strong>Thursday, November 5, 2026</strong> and will be removed from the NYSE list prior to the opening due to voluntary delisting of the issuing company (Hilton Worldwide Holdings Inc. - HLT) from the NYSE. The NYSE is required to suspend a \\"traded\\" debt security if the common stock or wholly owned subsidiary is no longer listed on the NYSE.</p>\\r\\n<table class=\\"table table-bordered\\" border=\\"1\\" width=\\"100%\\">\\r\\n<tbody>\\r\\n<tr>\\r\\n<td bgcolor=\\"#5BC0DE\\"><strong>Bond Symbol</strong></td>\\r\\n<td bgcolor=\\"#5BC0DE\\"><strong>Description</strong></td>\\r\\n<td style=\\"text-align: center;\\" bgcolor=\\"#5BC0DE\\"><strong>CUSIP</strong></td>\\r\\n<td style=\\"text-align: center;\\" bgcolor=\\"#5BC0DE\\"><strong>Coupon</strong></td>\\r\\n<td style=\\"text-align: center;\\" bgcolor=\\"#5BC0DE\\"><strong>Maturity</strong></td>\\r\\n</tr>\\r\\n<tr>\\r\\n<td>HLT/27</td>\\r\\n<td>Hilton Worldwide Finance LLC 4.875 04/01/2027</td>\\r\\n<td style=\\"text-align: center;\\">432891AK5</td>\\r\\n<td style=\\"text-align: center;\\">4.875</td>\\r\\n<td style=\\"text-align: center;\\">04/01/2027</td>\\r\\n</tr>\\r\\n</tbody>\\r\\n</table>", "marketLinks": ["NYSE BONDS"], "serviceLinks": ["Trading", "Market Data"], "severityLinks": [], "childNotifications": []}]}'
NASDAQ_TECHNICAL_RSS = '<rss xmlns:ns0="http://www.nasdaqtrader.com/" version="2.0"><channel><item>\n      <title>ETA2026-66 - Nasdaq Stock Market: Global Trading Hours Pre-Production Period Now Available</title>\n      <pubDate>Fri, 06 Nov 2026 20:00:00 GMT</pubDate>\n      <link>http://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2026-66</link>\n      <ns0:NewsCategory>Equity Trader Alert</ns0:NewsCategory>\n      <ns0:Alert>#2026-066</ns0:Alert>\n      <ns0:Markets>The Nasdaq Stock Market</ns0:Markets>\n      <ns0:WhatYouNeedToKnow />\n      <description>&lt;table width="100%" cellpadding="5"&gt;&lt;tr&gt;&lt;th align="left"&gt;News Category&lt;/th&gt;&lt;th align="left"&gt;Alert&lt;/th&gt;&lt;th align="left"&gt;Markets&lt;/th&gt;&lt;th align="left"&gt;What You Need To Know&lt;/th&gt;&lt;/tr&gt;&lt;tr&gt;&lt;td valign="top"&gt;Equity Trader Alert&lt;/td&gt;&lt;td valign="top"&gt;#2026-066&lt;/td&gt;&lt;td valign="top"&gt;The Nasdaq Stock Market&lt;/td&gt;&lt;td valign="top"&gt;&lt;/td&gt;&lt;/tr&gt;&lt;/table&gt;</description>\n    </item>\n    <item>\n      <title>ETA2026-64 - \tNasdaq Global Trading Hours: Nasdaqtrader.com Files</title>\n      <pubDate>Sat, 31 Oct 2026 01:30:00 GMT</pubDate>\n      <link>http://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2026-64</link>\n      <ns0:NewsCategory>Equity Trader Alert</ns0:NewsCategory>\n      <ns0:Alert>#2026-064</ns0:Alert>\n      <ns0:Markets>The Nasdaq Stock Market,NTX,The Nasdaq Options Market,Nasdaq PHLX,Post - Trade,Nasdaq PSX,NTX Options,Nasdaq ISE,Nasdaq GEMX,Nasdaq MRX</ns0:Markets>\n      <ns0:WhatYouNeedToKnow />\n      <description>&lt;table width="100%" cellpadding="5"&gt;&lt;tr&gt;&lt;th align="left"&gt;News Category&lt;/th&gt;&lt;th align="left"&gt;Alert&lt;/th&gt;&lt;th align="left"&gt;Markets&lt;/th&gt;&lt;th align="left"&gt;What You Need To Know&lt;/th&gt;&lt;/tr&gt;&lt;tr&gt;&lt;td valign="top"&gt;Equity Trader Alert&lt;/td&gt;&lt;td valign="top"&gt;#2026-064&lt;/td&gt;&lt;td valign="top"&gt;The Nasdaq Stock Market,NTX,The Nasdaq Options Market,Nasdaq PHLX,Post - Trade,Nasdaq PSX,NTX Options,Nasdaq ISE,Nasdaq GEMX,Nasdaq MRX&lt;/td&gt;&lt;td valign="top"&gt;&lt;/td&gt;&lt;/tr&gt;&lt;/table&gt;</description>\n    </item>\n    </channel></rss>'


def test_actual_nyse_american_arca_and_bonds_notices_do_not_block_primary_equity_calendar():
    url = 'https://www.nyse.com/api/notifications/public/system/1/summaries/filter?pageSize=20&pageNumber=0'
    assert api().discover_us('nyse', url, NYSE_NON_TARGET.encode(), AT) == []


def test_actual_nasdaq_preproduction_and_data_file_rollout_are_not_calendar_change_notices():
    url = 'https://www.nasdaqtrader.com/rss.aspx?feed=currentheadlines&amp;categorylist=2,6,7'
    assert api().discover_us('nasdaq', url, NASDAQ_TECHNICAL_RSS.encode(), AT) == []


def test_nyse_individual_symbol_resumption_is_irrelevant_even_with_broad_nyse_market_label():
    notice = json.loads(NYSE_CARTER)
    notice.update(marketLinks=['NYSE'], publishedDate=1793995508745,
        subject='NYSE - Trading Resumption in TOPS', body='<p>Trading in security TOPS resumes on November 9, 2026.</p>')
    url = 'https://www.nyse.com/api/notifications/public/system/1/summaries/filter?pageSize=20&pageNumber=0'
    assert api().discover_us('nyse', url, json.dumps({'data':[notice]}).encode(), AT) == []


def test_unknown_full_nyse_market_change_still_reaches_pending_instead_of_being_ignored():
    notice = json.loads(NYSE_CARTER)
    notice.update(marketLinks=['NYSE'], publishedDate=1793995508745,
        subject='NYSE equity markets - emergency trading suspension',
        body='<p>All NYSE equity markets: emergency suspension effective November 9, 2026; a later update will follow.</p>')
    url = 'https://www.nyse.com/api/notifications/public/system/1/summaries/filter?pageSize=20&pageNumber=0'
    assert api().discover_us('nyse', url, json.dumps({'data':[notice]}).encode(), AT) == [
        {'url': NYSE_NOTICE_URL, 'kind': 'NOTICE'}]
    assert api().parse_us('nyse', NYSE_NOTICE_URL, json.dumps(notice).encode(), AT) == []


def test_nyse_updated_summary_has_one_record_per_year_and_keeps_closed_and_reopened_dates():
    from pam.market.calendar_contracts import normalize_metadata
    notice = json.loads(NYSE_CARTER)
    notice['body'] = '<p>NYSE will be closed on Friday, November 27, 2026.</p>'
    notice['childNotifications'] = [dict(publishedDate=1793995508745,
        subject='NYSE markets reopening', body='<p>NYSE will reopen on Monday, November 30, 2026.</p>')]
    rows = api().parse_us('nyse', NYSE_NOTICE_URL, json.dumps(notice).encode(), AT)
    assert len(rows) == 1
    assert rows[0]['closed_dates'] == ['2026-11-27'] and rows[0]['open_dates'] == ['2026-11-30']
    assert rows[0]['published_on'] == '2026-11-06' and rows[0]['complete'] is False
    assert normalize_metadata(rows, source_key='nyse', captured_on=AT) == rows


def test_nyse_last_official_update_wins_for_the_same_effective_date():
    notice = json.loads(NYSE_CARTER)
    notice['body'] = '<p>NYSE will be closed on Friday, November 27, 2026.</p>'
    notice['childNotifications'] = [dict(publishedDate=1793995508745,
        subject='NYSE markets reopening', body='<p>NYSE will reopen on Friday, November 27, 2026.</p>')]
    rows = api().parse_us('nyse', NYSE_NOTICE_URL, json.dumps(notice).encode(), AT)
    assert len(rows) == 1 and rows[0]['closed_dates'] == []
    assert rows[0]['open_dates'] == ['2026-11-27'] and rows[0]['published_on'] == '2026-11-06'


def test_unparsed_global_child_update_cannot_leave_old_parent_market_status_active():
    notice = json.loads(NYSE_CARTER)
    notice['body'] = '<p>NYSE will be closed on Friday, November 27, 2026.</p>'
    notice['childNotifications'] = [dict(publishedDate=1793995508745,
        subject='NYSE equity markets - trading resumption update',
        body='<p>All NYSE equity markets: business as usual from November 27, 2026.</p>')]
    assert api().parse_us('nyse', NYSE_NOTICE_URL, json.dumps(notice).encode(), AT) == []


@pytest.mark.parametrize('body', [
    '<p>NYSE will be closed on Monday, November 9, 2026.</p>',
    '<p>All NYSE equity markets: emergency suspension effective November 9, 2026.</p>',
])
def test_full_market_change_in_official_body_is_discovered_even_with_generic_update_title(body):
    notice = json.loads(NYSE_CARTER)
    notice.update(marketLinks=['NYSE'], publishedDate=1793995508745,
        subject='NYSE Market Update', body=body)
    url = 'https://www.nyse.com/api/notifications/public/system/1/summaries/filter?pageSize=20&pageNumber=0'
    assert api().discover_us('nyse', url, json.dumps({'data': [notice]}).encode(), AT) == [
        {'url': NYSE_NOTICE_URL, 'kind': 'NOTICE'}]
