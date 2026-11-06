from datetime import date
from pam.market.source_check import compare


def test_same_raw_skips_parse_and_304_requires_verified_baseline():
    previous={'raw_sha256':'a','business':{'day':'2026-11-06','nav':'1.2'}}
    never=lambda _:(_ for _ in ()).throw(AssertionError('unchanged parse'))
    assert compare(previous,{'status':304},never).status=='UNCHANGED'
    assert compare(None,{'status':304},never).status=='UNKNOWN'
    assert compare(previous,{'status':200,'raw_sha256':'a'},never).status=='UNCHANGED'


def test_html_noise_same_day_correction_failure_and_regression():
    old={'raw_sha256':'a','business':{'source_date':'2026-11-06','nav':'1.2'}}
    response={'status':200,'raw_sha256':'b','body':b'new'}
    assert compare(old,response,lambda _:old['business']).status=='UNCHANGED'
    assert compare(old,response,lambda _:{'source_date':'2026-11-06','nav':'1.3'}).status=='CHANGED'
    assert compare(old,response,lambda _:{'source_date':'2026-11-05','nav':'1.3'}).status=='FAILED'
    assert compare(old,{'status':503},lambda _:{}).status=='FAILED'
