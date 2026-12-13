import re

_CODE = r'[0-9]{6}'
_DAY = r'20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日'
_NUMBER = r'(?:[1-9][0-9]{0,2}(?:,[0-9]{3})+|[0-9]{1,12})'
_TABLE_AMOUNT = _NUMBER + r'\.[0-9]{2}'
_OP = r'(?:申购(?:\(含定期定额投资\))?|转换转入|定期定额投资|定投)'
_OPS = rf'{_OP}(?:(?:、|及|以及|和){_OP}){{0,2}}'
_PARTIAL_QUALIFIER = re.compile(r'代销|部分销售|其他(?:申购)?限制|仅(?:限|适用|针对|接受|对)|除[^。;]{1,50}外|美元|机构(?:投资者|客户)')
_AUDIENCE = r'(?:机构(?:投资者|客户)|非个人(?:投资者|客户))'
_GENERAL_HEADING = re.compile(rf'(?P<verb>暂停|恢复)(?:大额)?(?P<ops>{_OPS})(?:业务)?(?:的)?公告$')
_UNSCOPED_RULE = re.compile(
    rf'(?:^|[。;,]|(?=本基金|同时))(?:本基金(?:管理人)?(?:将|已|决定)?|同时)?'
    rf'(?:暂停|恢复|停止|开放|调整|限制)(?:接受|办理)?(?:本基金的?)?(?:全部|所有)?(?:大额)?'
    rf'{_OPS}(?:业务(?:申请)?)?(?=[。;,]|$)'
)
_EXPANDED_SIMPLE_START = (
    rf'(?:(?:本基金管理人|本公司)(?:现)?决定|本基金)?自(?P<start>{_DAY})起(?:至(?P<end>{_DAY})止)?,?'
    r'(?P<verb>暂停|恢复)(?:接受|办理)?(?:本基金的?)?'
)
_EXPANDED_SIMPLE_END = (
    rf'(?P<ops>{_OPS})(?:业务(?:申请)?)?'
    r'(?P<open>,(?:且不设申购金额限制|不再限制申购金额|取消申购金额限制))?。'
)
_PERSONAL = r'(?:个人投资者|个人客户|自然人)'
_INSTITUTION = r'(?:机构投资者|机构客户)'
_JOIN = r'(?:、|和|及|以及|与)'
_ALL_INVESTORS = (rf'(?:全体投资者|所有投资者|(?:个人|{_PERSONAL}){_JOIN}{_INSTITUTION}|'
                  rf'(?:机构|{_INSTITUTION}){_JOIN}{_PERSONAL})')
_DIRECT = r'(?:(?:基金管理人|本基金管理人|本公司)的?)?直销(?:渠道|机构|中心)'
_ALL_SALES = rf'(?:(?:全部|所有|各)销售渠道|(?:全部|所有|各)销售机构\(含(?:本公司)?直销{_JOIN}代销\))'
_SCOPED_AUDIENCE = rf'(?:(?:面向|针对|对)?(?P<audience>{_ALL_INVESTORS}|{_PERSONAL})的?)?'
_SCOPED_CHANNEL = rf'(?:(?:通过|经由)?(?P<sales>{_ALL_SALES}|{_DIRECT})的?)?'
_SCOPED_RULE = re.compile(
    r'(?:^|(?<=[。;0-9]))' + _EXPANDED_SIMPLE_START + _SCOPED_AUDIENCE + _SCOPED_CHANNEL + _EXPANDED_SIMPLE_END
)
_SCOPE_WORDS = re.compile(rf'{_ALL_INVESTORS}|{_PERSONAL}|{_AUDIENCE}|法人(?:投资者|客户)|仅(?:向|面向)机构|'
                          r'销售(?:机构|渠道)|代销|直销')
_CONTINUING_HISTORY = re.compile(rf'基金代码:(?P<code>{_CODE})\)自(?P<start>{_DAY})起暂停(?P<ops>{_OPS})业务。')
_TABLE_ROW_END = r'(?=下属分级基金的限制|2[.、]其他需要提示的事项|本基金管理人(?:原)?决定自)'
_SHARE_CODE_LABEL = r'下属分级基金的(?:交易代码|基金代码)'
_SHARE_CLASS_LABEL = r'下属分级基金的(?:基金简称|简称|份额类别)'
_CLASS_SUFFIX = r'(?:类(?:基金)?(?:份额)?)?'
_SHORT_SHARE_SCOPE = re.compile(rf'[\u4e00-\u9fff0-9][ACEIY](?:{_CLASS_SUFFIX}[、,/及和][ACEIY])*'
                                rf'{_CLASS_SUFFIX}(?=暂停|恢复|调整|因分红|分红|收益分配)')
_PUBLICATION_LABEL = r'公告(?:送出日期|发布日期|日期)'
_PUBLICATION_DAY = rf'(?:{_DAY}|20[0-9]{{2}}-[0-9]{{2}}-[0-9]{{2}}(?![0-9]))'
_PUBLICATION_FOOTER = re.compile(
    rf'(?:\r?\n|。)[ \t]*(?P<day>{_PUBLICATION_DAY})[。.]?(?:\s*第[0-9]+页共[0-9]+页)?\s*$'
)
_DIVIDEND_OP = rf'(?:{_OP}|赎回|转换转出)'
_DIVIDEND_OPS = rf'{_DIVIDEND_OP}(?:(?:、|及|以及|和){_DIVIDEND_OP}){{0,4}}'
_DIVIDEND_ACTION = r'暂停(?:(?:及|并)恢复)?'
_EFFECTIVE_FROM = rf'[自于](?P<day>{_DAY})起,?'
_RULE_BOUNDARY = r'(?:^|(?<=[。;0-9])|(?<=其他需要提示的事项))'
_OPERATIVE_START = _RULE_BOUNDARY + r'(?:(?:本基金管理人|本公司)(?:现)?决定|本基金)?'
_BUSINESS = r'(?:业务(?:申请)?)?'
_NOTICE_END = r'(?:业务)?的?(?:提示性)?公告$'
_LARGE_OPS = rf'(?:大额)?{_OP}(?:(?:、|及|以及|和)(?:大额)?{_OP}){{0,2}}'
_SHARE_QUALIFIER = re.compile(
    rf'{_SHORT_SHARE_SCOPE.pattern}|[A-Z]类|[A-Z](?:基金)?份额|{_SHARE_CLASS_LABEL}|{_SHARE_CODE_LABEL}|'
    r'(?:基金)?份额(?:代码|类别|简称)|分级基金|(?:该|本|部分|指定|不同|按|人民币|美元|外币)份额|'
    r'(?:基金简称|基金名称):?[^。;,]{1,120}(?<=[\u4e00-\u9fff0-9)])[A-Z](?=[。;,]|$)|'
    r'[A-Z](?:类)?(?:人民币|美元)|美元|外币|场内|场外'
)
_UNEXPLAINED_LIMIT = re.compile(r'限额|限制|上限|不得超过|累计金额|不超过|余额|暂不|除外|另行公告')
_UNEXPLAINED_CHANGE = re.compile(r'暂停|恢复|开放|调整|停止|取消|' + _UNEXPLAINED_LIMIT.pattern)
_CAP_ROW = re.compile(rf'下属分级基金的限制([^。;]{{1,768}}?){_TABLE_ROW_END}')
_V6_RMB_CLASSES = rf'(?:[A-Z]类(?:基金)?(?:份额)?{_JOIN}){{0,9}}[A-Z]类(?:基金)?人民币(?:基金)?份额'
_V6_RMB_RESUME = (
    rf'(?:恢复(?:接受|办理)?(?:本基金的?)?(?P<trailing>{_V6_RMB_CLASSES})的?|'
    rf'(?P<leading>{_V6_RMB_CLASSES})恢复(?:接受|办理)?)'
    rf'(?P<ops>{_OPS})'
)
_COMBINED_PURCHASE = r'申购\(含定期定额投资\)'
_COMBINED_HEADING = re.compile(rf'调整大额{_COMBINED_PURCHASE}业务的公告$')
