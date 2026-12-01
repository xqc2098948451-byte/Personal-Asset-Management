"""Evidence-based acquisition explanations. Unknown never means source absence."""
import re

EXPLANATIONS = {
    'REPORT_PERIOD_NOT_COVERED': ('NOT_DISCLOSED','已识别本份额报告表，但没有覆盖完整期间的收益；不以成立以来收益替代。'),
    'REPORT_TABLE_LAYOUT_UNSUPPORTED': ('TECHNICAL','报告已取得，份额或收益表版式尚未成功解析。'),
    'FULL_PERIOD_RETURN_MISSING': ('UNCONFIRMED','完整期间收益尚未核实；旧记录不能证明官方未披露。'),
    'AMBIGUOUS_REPORT_TABLE': ('TECHNICAL','报告收益表存在多个匹配值，需要核对解析。'),
    'BENCHMARK_PERIOD_RETURN_MISSING': ('NOT_COLLECTED','尚未取得合格的本期基准NAV总回报。'),
    'EID_SUMMARY_PURCHASE_NOT_EXPLICIT': ('NOT_DISCLOSED','已取得的产品概要没有明确申购费条款，须继续核对官方招募说明书。'),
    'EID_SUMMARY_PROSPECTUS_NOT_DISCLOSED': ('NOT_DISCLOSED','本次完整官方目录中没有可采用的招募说明书；不推断申购费为0。'),
    'EID_SUMMARY_SUBSCRIPTION_CLAUSE_UNSUPPORTED': ('TECHNICAL','官方招募说明书已取得，申购费条款尚未成功结构化。'),
    'EID_PRODUCT_SUMMARY_NOT_COLLECTED': ('NOT_COLLECTED','尚未取得通过校验的官方产品资料。'),
    'DOMESTIC_REPORT_MISSING': ('NOT_COLLECTED','尚未取得本期合格报告；不能据此判断官方没有资料。'),
    'FX_ENDPOINT_MISSING': ('NOT_COLLECTED','尚未取得期间端点汇率。'),
}


def diagnostic(code):
    code = code if type(code) is str else ''
    if code in EXPLANATIONS:
        category,message=EXPLANATIONS[code]
    elif re.search(r'HTTP_(401|403|405|412)$',code):
        category,message='RESTRICTED','来源拒绝访问；保留失败，不能判断为没有资料。'
    elif re.search(r'HTTP_429$|BUDGET|WINDOW|EXPIRED|BACKOFF|DEFERRED',code):
        category,message='DEFERRED','受限流、额度或采集窗口限制，等待下一合法计划。'
    elif re.search(r'HTTP_5[0-9]{2}$',code):
        category,message='SOURCE_ERROR','来源服务暂时异常；不代表官方没有资料。'
    elif code:
        category,message='TECHNICAL','采集或校验未完成，请按具体错误码排查；不代表官方没有资料。'
    else:
        category,message='UNCONFIRMED','暂无足够证据判断缺失原因。'
    return dict(category=category,reason=code,message=message)


def failure_code(exc,prefix):
    """Stable safe code only: never expose response text, URLs or credentials."""
    import httpx
    if isinstance(exc,httpx.HTTPStatusError):return prefix+'_HTTP_'+str(exc.response.status_code)
    if isinstance(exc,httpx.TimeoutException):return prefix+'_NETWORK_TIMEOUT'
    if isinstance(exc,httpx.TransportError):return prefix+'_NETWORK_TRANSPORT'
    text=str(exc)
    return text if re.fullmatch(prefix+r'_[A-Z0-9_]{1,48}',text) else prefix+'_VALIDATION_FAILED'


def catalog_checks(report):
    """Use validated receipt outcomes, never rewrite the announcement's dates."""
    result={}
    for item in report.get('items',[]):
        success=item['status'] in ('PUBLISHED','UNCHANGED_RECONFIRMED')
        result[item['code']]=dict(status=item['status'],reason=item['reason'] or None,
            checked_at=report.get('checked_at') if success else None,
            attempted_at=report.get('attempted_at'))
    return result


def latest_catalog_checks():
    from django.core.exceptions import ValidationError
    from django.db import DatabaseError
    from pam.api.system_health import _collection_profile
    from .collection_reports import read_collection_reports
    try:
        profile=_collection_profile()
        if profile is None or not (profile.data_root/'source-collection').exists():return {}
        if getattr(profile, 'announcement_split_from', None) is not None:
            from django.utils import timezone
            from .announcement_checks import latest

            return {code: dict(status=item['result'], reason=item['reason'],
                        checked_at=(item['checked_at'].isoformat() if item['result'] != 'FAILED' else None),
                        attempted_at=item['checked_at'].isoformat())
                    for code, item in latest(timezone.now()).items()}
        reports=read_collection_reports(profile,sources=('SOURCE04',))
        return catalog_checks(reports.get('SOURCE04',{}))
    except (ValueError,TypeError,KeyError,OSError,ValidationError,DatabaseError):
        return {}


def outcome_health(results):
    failed=next((r for r in results if r['status']=='FAILED'),None)
    if failed:return dict(status='FAILED',reason=failed['reason'])
    changed=any(r['reason']=='EID_SUMMARY_PUBLISHED' for r in results)
    return dict(status='CHANGED' if changed else 'UNCHANGED',reason=None)
