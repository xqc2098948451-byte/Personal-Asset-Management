from datetime import datetime, date, timezone
import json
import pytest
from pam.market.daily_reference_parsers import parse_close

AT=datetime(2026,11,5,15,tzinfo=timezone.utc)


def bars(code='SPX'):
    return json.dumps(dict(rc=0,data=dict(code=code,market=100,name='标普500' if code=='SPX' else '纳斯达克100',
        klines=['2026-11-03,10,11,12,9,0,0,0,0,0,0','2026-11-04,11,12,13,10,0,0,0,0,0,0',
                '2026-11-05,12,13,14,11,0,0,0,0,0,0']))).encode()


def xau():
    rows=[dict(date=d,open='4000',high='4100',low='3900',close=c,volume='0',position='0',s='0')
        for d,c in [('2026-11-03','4000'),('2026-11-04','4050'),('2026-11-05','4080')]]
    return ("/*<script>location.href='//sina.com';</script>*/\nvar _pam_xau=("+json.dumps(rows)+');').encode()


@pytest.mark.parametrize('key,body,close,change',[('SP500',bars(),'12','1'),
    ('NASDAQ100',bars('NDX100'),'12','1'),('XAU_CFD',xau(),'4050','50')])
def test_exact_mainland_completed_day_excludes_live_bar(key,body,close,change):
    value=parse_close(key,body,captured_at=AT,requested_date=date(2026,11,4))
    assert value['close']==close and value['change']==change and value['business_date']=='2026-11-04'
    assert value['version']=='DAILY_MARKET_REFERENCE_V2'
    if key=='XAU_CFD': assert value['variant']=='CFD_REFERENCE_CLOSE'


@pytest.mark.parametrize('key,body',[('NASDAQ100',bars('NDX')),('SP500',bars('NDX100')),
    ('XAU_CFD',xau()+b';alert(1)'),('XAU_CFD',xau().replace(b'4050',b'1e3')),
    ('SP500',bars().replace(b'11,12,13,10',b'11,99,13,10'))])
def test_wrong_index_script_or_ohlc_does_not_publish(key,body):
    with pytest.raises(ValueError): parse_close(key,body,captured_at=AT,requested_date=date(2026,11,4))


def test_cfd_daily_reference_does_not_admit_or_validate_twenty_year_history():
    rows=[dict(date='2006-11-06',open='0',high='0',low='0',close='0')]+[
        dict(date=f'2026-10-{d}',open='4000',high='4100',low='3900',close=str(4000+d)) for d in range(20,29)]
    body=("/*<script>location.href='//sina.com';</script>*/\nvar _pam_xau=("+json.dumps(rows)+');').encode()
    value=parse_close('XAU_CFD',body,captured_at=AT,requested_date=date(2026,11,4))
    assert value['business_date']=='2026-10-28' and value['close']=='4028'
