"""Forward-only guards; retain literal historical V1 rows and spent daily caps."""
from importlib import import_module
from django.db import migrations


def forward(apps,editor):
    previous=import_module(__package__+'.0026_daily_market_references')
    previous.reverse_guards(apps,editor)
    class ForwardEditor:
        def execute(self,sql):
            if 'daily_reference_attempt_binding' in sql:
                sql=sql.replace("('SP500','NASDAQ100','SGE_AU9999')","('SP500','NASDAQ100','SGE_AU9999','XAU_CFD')")
                sql=sql.replace('a.feed_key=NEW.feed_key AND a.initial=1','a.feed_key=NEW.feed_key AND a.host=NEW.host AND a.initial=1')
                old="(NEW.host IS NOT 'fred.stlouisfed.org' OR NEW.request_url IS NOT 'https://fred.stlouisfed.org/series/'||NEW.feed_key)"
                base='https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=100.'
                tail='&klt=101&fqt=0&lmt=5&end=20500101&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61'
                current="(NEW.host='push2his.eastmoney.com' AND NEW.request_url='"+base+"'||CASE NEW.feed_key WHEN 'SP500' THEN 'SPX' ELSE 'NDX100' END||'"+tail+"')"
                historical="(NEW.host='fred.stlouisfed.org' AND NEW.request_url='https://fred.stlouisfed.org/series/'||NEW.feed_key)"
                sql=sql.replace(old,'NOT ('+current+' OR '+historical+')')
                sql=sql.replace("        BEGIN SELECT RAISE", "          OR (NEW.feed_key='XAU_CFD' AND (NEW.host IS NOT 'stock2.finance.sina.com.cn' OR NEW.request_url IS NOT 'https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_pam_xau=/GlobalFuturesService.getGlobalFuturesDailyKLine?symbol=XAU'))\n        BEGIN SELECT RAISE")
            if 'daily_reference_snapshot_binding' in sql:
                sql=sql.replace("('SP500','NASDAQ100','SGE_AU9999')","('SP500','NASDAQ100','SGE_AU9999','XAU_CFD')")
                sql=sql.replace("json_extract(NEW.payload,'$.version') IS NOT 'DAILY_MARKET_REFERENCE_V1'","coalesce(json_extract(NEW.payload,'$.version'),'') NOT IN ('DAILY_MARKET_REFERENCE_V1','DAILY_MARKET_REFERENCE_V2')")
            editor.execute(sql)
    previous.guards(apps,ForwardEditor())


class Migration(migrations.Migration):
    dependencies=[('market','0027_fund_fee_references')]
    operations=[migrations.RunPython(forward,migrations.RunPython.noop)]
