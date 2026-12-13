"""Parse explicit public purchase rules for monitoring. No trading decisions."""

from collections.abc import Mapping
from datetime import date, timedelta
from decimal import Decimal
import re
import unicodedata


LEGACY_PARSER_VERSION = 'PURCHASE_MONITOR_NOTICE_V1'
SCOPE_PARSER_VERSION = 'PURCHASE_MONITOR_NOTICE_V2'
DIVIDEND_PARSER_VERSION = 'PURCHASE_MONITOR_NOTICE_V3'
CUSTOMER_SCOPE_PARSER_VERSION = 'PURCHASE_MONITOR_NOTICE_V4'
NOTICE_V5 = 'PURCHASE_MONITOR_NOTICE_V5'
NOTICE_V6 = 'PURCHASE_MONITOR_NOTICE_V6'
NOTICE_V6_1 = 'PURCHASE_MONITOR_NOTICE_V6_1'
NOTICE_V7 = 'PURCHASE_MONITOR_NOTICE_V7'
# Keep V7 replay-only. The automatic deduction reader still assumes single-share caps.
PARSER_VERSION = NOTICE_V6_1
COMBINED_AGGREGATION = 'DAILY_ACCOUNT_COMBINED'
SUPPORTED_PARSER_VERSIONS = (LEGACY_PARSER_VERSION, SCOPE_PARSER_VERSION, DIVIDEND_PARSER_VERSION,
                             CUSTOMER_SCOPE_PARSER_VERSION, NOTICE_V5, NOTICE_V6, NOTICE_V6_1)
REPLAY_PARSER_VERSIONS = (*SUPPORTED_PARSER_VERSIONS, NOTICE_V7)
_CODE = r'[0-9]{6}'
_DAY = r'20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日'
_NUMBER = r'(?:[1-9][0-9]{0,2}(?:,[0-9]{3})+|[0-9]{1,12})'
_AMOUNT_WAN = _NUMBER + r'(?:\.[0-9]{1,2})?万元'
_TABLE_AMOUNT = _NUMBER + r'\.[0-9]{2}'
_OP = r'(?:申购(?:\(含定期定额投资\))?|转换转入|定期定额投资|定投)'
_OPS = rf'{_OP}(?:(?:、|及|以及|和){_OP}){{0,2}}'
_TERM = '单个基金账户对本基金单个基金份额日累计金额超过'
_REJECT = rf'{_TERM}(?P<cap>{_AMOUNT_WAN})\(不含(?P<excluded>{_AMOUNT_WAN})\)的(?P<ops>{_OPS})业务申请'
_LIMIT_CLAUSE = re.compile(rf'本基金管理人决定自(?P<day>{_DAY})起暂停接受{_REJECT}(?=[,。])')
_REMOVAL_CLAUSE = re.compile(rf'(?:本基金管理人)?现决定自(?P<day>{_DAY})起恢复接受{_REJECT}(?=。)')
_PREVIOUS_CLAUSE = re.compile(rf'本基金管理人原决定自(?P<day>{_DAY})起暂停接受{_REJECT}(?=[(。;,])')
_PERMITTED_CLAUSE = re.compile(
    rf'自(?P<day>{_DAY})起,在暂停本基金[^。;]{{1,120}}期间,本基金单日单个基金账户单个基金份额'
    rf'累计金额(?P<cap>{_AMOUNT_WAN})\(含(?P<included>{_AMOUNT_WAN})\)以下的(?P<ops>{_OPS})业务'
    r'(?:以及赎回(?:、转换转出等)?业务)?正常办理。'
)
_SIMPLE_CLAUSE = re.compile(
    rf'本基金管理人决定自(?P<start>{_DAY})起(?:至(?P<end>{_DAY})止)?[,]?'
    rf'(?P<verb>暂停|恢复)(?:接受|办理)(?:本基金)?(?P<customer>个人投资者的?)?'
    rf'(?P<channel>直销渠道的?)?(?P<ops>{_OPS})业务(?:申请)?(?P<open>,且不设申购金额限制)?。'
)
_PARTIAL_QUALIFIER = re.compile(r'代销|部分销售|其他(?:申购)?限制|仅(?:限|适用|针对|接受|对)|除[^。;]{1,50}外|美元|机构(?:投资者|客户)')
_DATED_CHANGE = re.compile(rf'{_DAY}起,?(?:暂停|恢复|调整|取消|开放|停止|限制)')
_FEE_ONLY_HEADING = re.compile(rf'{_OP}(?:费率|费用)(?:优惠|折扣)(?:活动)?(?:的)?公告$')
_INSTITUTIONAL_HEADING = re.compile(rf'(暂停|恢复)(?:接受|办理)?机构(?:投资者|客户)的?(?:大额)?({_OPS})业务的公告$')
_INSTITUTIONAL_CLAUSE = re.compile(rf'{_DAY}起,?(暂停|恢复)(?:接受|办理)机构(?:投资者|客户)的?(?:大额)?({_OPS})业务(?=[,。])')
_PERSONAL_MENTION = re.compile(r'(?:个人投资者|个人客户|自然人)[^。;]{0,80}')
_AUDIENCE = r'(?:机构(?:投资者|客户)|非个人(?:投资者|客户))'
_INVESTOR_HEADING = re.compile(
    rf'(?P<verb>暂停|恢复)?(?:接受|办理)?(?:面向|针对|对)?{_AUDIENCE}的?(?:大额)?'
    rf'(?P<ops>{_OPS})(?:业务)?(?:的)?(?:提示性)?公告$'
)
_GENERAL_HEADING = re.compile(rf'(?P<verb>暂停|恢复)(?:大额)?(?P<ops>{_OPS})(?:业务)?(?:的)?公告$')
_INVESTOR_CLAUSE = re.compile(
    rf'(?P<day>{_DAY})起,?(?P<verb>暂停|恢复)(?:接受|办理)?(?:本基金的?)?'
    rf'(?:面向|针对|对)?{_AUDIENCE}的?(?:大额)?(?P<ops>{_OPS})(?:业务(?:申请)?)?(?=[,。;]|$)'
)
_INVESTOR_LIMIT_REMOVAL = re.compile(
    rf'(?P<day>{_DAY})起,?取消(?:本基金)?对{_AUDIENCE}的?大额(?P<ops>{_OPS})的限制'
    rf'(?:,恢复办理(?:本基金的?)?正常(?P<resumed_ops>{_OPS})业务)?(?=[。;]|$)'
)
_INVESTOR_SCOPE = re.compile(rf'(?:本公告|本次(?:业务)?调整)仅(?:适用于|针对|对){_AUDIENCE}(?=[。;]|$)')
_SCOPED_GENERIC_CLAUSE = re.compile(
    rf'(?P<day>{_DAY})起,?(?P<verb>暂停|恢复)(?:接受|办理)?(?:本基金的?)?(?:大额)?'
    rf'(?P<ops>{_OPS})(?:业务(?:申请)?)?(?=[,。;]|$)'
)
_PERSONAL_CLAUSE = re.compile(r'(?<!非)个人投资者|(?<!非)个人客户|自然人')
_PERSONAL_UNCHANGED = re.compile(
    rf'(?:本公告|本次(?:业务)?调整)?不(?:影响|涉及)(?:个人投资者|个人客户|自然人)的?(?:大额)?{_OPS}业务'
)
_UNSCOPED_RULE = re.compile(
    rf'(?:^|[。;,]|(?=本基金|同时))(?:本基金(?:管理人)?(?:将|已|决定)?|同时)?'
    rf'(?:暂停|恢复|停止|开放|调整|限制)(?:接受|办理)?(?:本基金的?)?(?:全部|所有)?(?:大额)?'
    rf'{_OPS}(?:业务(?:申请)?)?(?=[。;,]|$)'
)
_T_SHARE = r'T类(?:基金)?份额+'
_T_ACTION = r'(?:暂停|恢复|调整)'
_T_SHARE_CHANGE = re.compile(rf'{_T_SHARE}{_T_ACTION}(?:大额)?申购')
_T_DATED_RULE = re.compile(
    rf'{_DAY}起,?(?:本基金的?)?(?:{_T_SHARE}{_T_ACTION}(?:接受|办理)?|'
    rf'{_T_ACTION}(?:接受|办理)?(?:本基金的?)?{_T_SHARE}的?)(?:大额)?{_OPS}(?:业务)?(?=[。;,]|$)'
)
_EXPANDED_SIMPLE_START = (
    rf'(?:(?:本基金管理人|本公司)(?:现)?决定|本基金)?自(?P<start>{_DAY})起(?:至(?P<end>{_DAY})止)?,?'
    r'(?P<verb>暂停|恢复)(?:接受|办理)?(?:本基金的?)?'
)
_EXPANDED_SIMPLE_END = (
    rf'(?P<ops>{_OPS})(?:业务(?:申请)?)?'
    r'(?P<open>,(?:且不设申购金额限制|不再限制申购金额|取消申购金额限制))?。'
)
_EXPANDED_SIMPLE_CLAUSE = re.compile(
    _EXPANDED_SIMPLE_START + r'(?P<customer>个人投资者的?)?(?P<channel>直销渠道的?)?' + _EXPANDED_SIMPLE_END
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
_SCOPED_HEADING = re.compile(
    rf'(?P<verb>暂停及恢复|暂停|恢复)(?:接受|办理)?{_SCOPED_AUDIENCE}{_SCOPED_CHANNEL}'
    rf'(?P<rule>(?:大额)?{_OPS}(?:业务)?(?:的)?公告)$'
)
_SCOPED_RULE = re.compile(
    r'(?:^|(?<=[。;0-9]))' + _EXPANDED_SIMPLE_START + _SCOPED_AUDIENCE + _SCOPED_CHANNEL + _EXPANDED_SIMPLE_END
)
_SCOPE_STATEMENT = re.compile(
    rf'(?:^|(?<=[。;]))(?:本公告|本次(?:业务)?调整)(?:仅)?(?:适用于|适用对象为|面向|针对)'
    rf'(?:(?P<audience>{_ALL_INVESTORS}|{_PERSONAL})|(?P<sales>{_ALL_SALES}|{_DIRECT}))(?=[。;]|$)'
)
_INSTITUTION_SCOPE = re.compile(
    rf'(?:本公告|本次(?:业务)?调整)适用对象为{_AUDIENCE}(?=[。;]|$)'
)
_SALES_CONTACT = re.compile(r'(?:^|(?<=[。;]))投资者可(?:通过|向)(?:本基金的?)?各?销售机构咨询'
                            r'(?:有关|相关)?详情(?=[。;]|$)')
_SCOPE_WORDS = re.compile(rf'{_ALL_INVESTORS}|{_PERSONAL}|{_AUDIENCE}|法人(?:投资者|客户)|仅(?:向|面向)机构|'
                          r'销售(?:机构|渠道)|代销|直销')
_CONTINUING_HISTORY = re.compile(rf'基金代码:(?P<code>{_CODE})\)自(?P<start>{_DAY})起暂停(?P<ops>{_OPS})业务。')
_TABLE_ROW_END = r'(?=下属分级基金的限制|2[.、]其他需要提示的事项|本基金管理人(?:原)?决定自)'
_SHARE_CODE_LABEL = r'下属分级基金的(?:交易代码|基金代码)'
_SHARE_CLASS_LABEL = r'下属分级基金的(?:基金简称|简称|份额类别)'
_SEPARATOR = r'[、,/]'
_CLASS_SUFFIX = r'(?:类(?:基金)?(?:份额)?)?'
_CLASS_NAME = r'[\u4e00-\u9fffA-Za-z0-9().-]*?'
_SHORT_SHARE_SCOPE = re.compile(rf'[\u4e00-\u9fff0-9][ACEIY](?:{_CLASS_SUFFIX}[、,/及和][ACEIY])*'
                                rf'{_CLASS_SUFFIX}(?=暂停|恢复|调整|因分红|分红|收益分配)')
_PUBLICATION_LABEL = r'公告(?:送出日期|发布日期|日期)'
_PUBLICATION_DAY = rf'(?:{_DAY}|20[0-9]{{2}}-[0-9]{{2}}-[0-9]{{2}}(?![0-9]))'
_FUND_CODE_LABEL = r'基金主代码|(?<!下属分级基金的)(?<!分级)(?<!份额)基金代码'
_PUBLICATION_FOOTER = re.compile(
    rf'(?:\r?\n|。)[ \t]*(?P<day>{_PUBLICATION_DAY})[。.]?(?:\s*第[0-9]+页共[0-9]+页)?\s*$'
)
_DIVIDEND_OP = rf'(?:{_OP}|赎回|转换转出)'
_DIVIDEND_OPS = rf'{_DIVIDEND_OP}(?:(?:、|及|以及|和){_DIVIDEND_OP}){{0,4}}'
_DIVIDEND_ACTION = r'暂停(?:(?:及|并)恢复)?'
_DIVIDEND_HEADING = re.compile(rf'(?:分红|收益分配){_DIVIDEND_ACTION}(?P<ops>{_DIVIDEND_OPS})(?:业务)?(?:的)?公告$')
_DIVIDEND_CLAUSES = re.compile(
    rf'(?:^|(?<=[。;]))(?:本基金(?:管理人)?(?:决定|将)?)?[自于](?P<start>{_DAY})'
    rf'(?P<ex>\(除息日\))?起?,?暂停(?:办理|接受)?(?:本基金的?)?(?P<suspended>{_DIVIDEND_OPS})业务[,。;]'
    rf'并?(?:本基金(?:将)?)?[自于](?P<resume>{_DAY})起?,?恢复(?:办理|接受)?(?:本基金的?)?'
    rf'(?:(?P<resumed>{_DIVIDEND_OPS})|上述)业务。'
)
_DIVIDEND_DATE = re.compile(rf'(?:(?<![\u4e00-\u9fff])|(?<=日))(?:除息日|'
                            rf'(?P<verb>暂停|恢复)(?P<op>{_DIVIDEND_OP})(?:起始日|恢复日|日期|日))'
                            rf'[:为]?(?P<day>{_DAY})')
_DIVIDEND_OTHER_RULE = re.compile(rf'(?:暂停|恢复|停止|开放|调整|取消|限制)[^。;]{{0,40}}{_DIVIDEND_OP}|'
                                  r'限额|金额限制|申购金额上限|超过|仅|部分|美元|外币|机构(?:投资者|客户)|个人投资者|直销|代销')
_AMOUNT_LABELS = {
    'PURCHASE': ('申购金额',),
    'DCA': ('大额定期定额投资金额', '大额定期定额投资'),
    'TRANSFER_IN': ('转换转入金额',),
}

_EFFECTIVE_FROM = rf'[自于](?P<day>{_DAY})起,?'
_RULE_BOUNDARY = r'(?:^|(?<=[。;0-9])|(?<=其他需要提示的事项))'
_OPERATIVE_START = _RULE_BOUNDARY + r'(?:(?:本基金管理人|本公司)(?:现)?决定|本基金)?'
_CURRENT_SIMPLE_RULE = re.compile(_RULE_BOUNDARY + _EXPANDED_SIMPLE_CLAUSE.pattern)
_ACTION = r'(?P<verb>暂停|恢复)(?:接受|办理)?'
_BUSINESS = r'(?:业务(?:申请)?)?'
_NOTICE_END = r'(?:业务)?的?(?:提示性)?公告$'
_LARGE_OPS = rf'(?:大额)?{_OP}(?:(?:、|及|以及|和)(?:大额)?{_OP}){{0,2}}'
_INSTITUTIONAL_AUDIENCE = rf'(?:面向|针对|对)?(?:(?:非直销|直销|代销)渠道的?)?{_AUDIENCE}的?'
_INSTITUTIONAL_NOTICE = re.compile(rf'{_ACTION}{_INSTITUTIONAL_AUDIENCE}(?P<ops>{_LARGE_OPS}){_NOTICE_END}')
_INSTITUTIONAL_CHANGE = re.compile(
    rf'{_OPERATIVE_START}{_EFFECTIVE_FROM}{_ACTION}(?:本基金的?)?{_INSTITUTIONAL_AUDIENCE}'
    rf'(?P<ops>{_LARGE_OPS}){_BUSINESS}(?=[,。;]|$)'
)
_SHARE_SUFFIX = r'类(?:基金)?份额+'
_CLASS_CHANGE = (
    rf'(?:(?P<leading_class>[A-Z]){_SHARE_SUFFIX}(?P<leading_action>暂停|恢复)(?:接受|办理)?|'
    rf'(?P<trailing_action>暂停|恢复)(?:接受|办理)?(?:本基金的?)?(?P<trailing_class>[A-Z]){_SHARE_SUFFIX}的?)'
    rf'(?P<ops>{_LARGE_OPS})'
)
_CLASS_NOTICE = re.compile(_CLASS_CHANGE + _NOTICE_END)
_CLASS_RULE = re.compile(rf'{_OPERATIVE_START}{_EFFECTIVE_FROM}(?:本基金的?)?{_CLASS_CHANGE}{_BUSINESS}(?=[。;,]|$)')
_SHARE_QUALIFIER = re.compile(
    rf'{_SHORT_SHARE_SCOPE.pattern}|[A-Z]类|[A-Z](?:基金)?份额|{_SHARE_CLASS_LABEL}|{_SHARE_CODE_LABEL}|'
    r'(?:基金)?份额(?:代码|类别|简称)|分级基金|(?:该|本|部分|指定|不同|按|人民币|美元|外币)份额|'
    r'(?:基金简称|基金名称):?[^。;,]{1,120}(?<=[\u4e00-\u9fff0-9)])[A-Z](?=[。;,]|$)|'
    r'[A-Z](?:类)?(?:人民币|美元)|美元|外币|场内|场外'
)
_UNEXPLAINED_LIMIT = re.compile(r'限额|限制|上限|不得超过|累计金额|不超过|余额|暂不|除外|另行公告')
_UNEXPLAINED_CHANGE = re.compile(r'暂停|恢复|开放|调整|停止|取消|' + _UNEXPLAINED_LIMIT.pattern)
_CAP_ROW = re.compile(rf'下属分级基金的限制([^。;]{{1,768}}?){_TABLE_ROW_END}')
_ADJUST_HEADING = re.compile(rf'调整(?P<ops>{_LARGE_OPS})(?:业务)?(?:的)?(?:金额)?上限(?:的)?公告$')
_DAILY_SHARE = r'(?:单个基金账户对本基金单个基金份额日|单日单个基金账户(?:对本基金)?单个基金份额)累计'
_CAP_AMOUNT = rf'{_NUMBER}(?:\.[0-9]{{1,2}})?万?元'
_ADJUST_START = rf'{_OPERATIVE_START}{_EFFECTIVE_FROM}(?:将|调整)?(?:本基金的?)?{_DAILY_SHARE}(?P<ops>{_LARGE_OPS})'
_ADJUST_AMOUNT = rf'(?P<separate>分别)?(?:调整)?为(?P<cap>{_CAP_AMOUNT})(?:\(含(?P<included>{_CAP_AMOUNT})?\))?。'
_ADJUST_RULE = re.compile(
    _ADJUST_START + r'(?:业务)?(?:的)?(?:金额)?上限' + _ADJUST_AMOUNT
)
_V6_ADJUST_RULE = re.compile(
    _ADJUST_START + r'(?:业务)?(?:的)?(?:金额上限|上限|金额限制|限额)' + _ADJUST_AMOUNT
)
_RESUME_CAP_RULE = re.compile(
    rf'{_RULE_BOUNDARY}(?:本基金管理人|本公司)?(?:现)?决定自(?P<day>{_DAY})起,?恢复接受{_REJECT}(?=。)'
)
_REMINDER_HEADING = re.compile(rf'(?:继续)?暂停(?P<ops>{_OPS})业务的提示性公告$')
_REMINDER_HISTORY = re.compile(
    rf'(?:(?:{_RULE_BOUNDARY}|(?<=\())基金代码:?(?P<code>{_CODE})\)|{_RULE_BOUNDARY}本基金(?:管理人)?(?:原决定)?)'
    rf'{_EFFECTIVE_FROM}暂停(?:接受|办理)?(?:本基金的?)?(?P<ops>{_OPS})业务。'
)
_REMINDER_CONFIRMATION = re.compile(
    rf'{_RULE_BOUNDARY}(?:本基金|本公司决定)(?:继续|仍|目前仍)暂停(?:接受|办理)?(?:本基金的?)?'
    rf'(?P<ops>{_OPS})(?:业务)?。'
)
_REMINDER_FUTURE = re.compile(
    rf'{_RULE_BOUNDARY}恢复(?:(?:接受|办理)?(?:本基金的?)?(?P<ops>{_OPS})业务的)?(?:具体)?时间将另行公告。'
)
_V6_TARGET = rf'(?:{_AUDIENCE}|(?:[A-Z]类)?美元(?:现汇|现钞)?(?:基金)?份额|[A-Z]{_SHARE_SUFFIX})'
_V6_EXCLUSIVE = r'(?:仅(?:限于|限|适用于|适用|针对|面向|对)|只(?:针对|面向|适用于)|适用对象为)'
_V6_OUTSIDE_STATEMENT = re.compile(
    rf'(?:^|(?<=[。;]))(?:本公告|本次(?:业务)?调整){_V6_EXCLUSIVE}(?P<scope>{_V6_TARGET})(?=[。;]|$)'
)
_V6_SCOPE_PREFIX = rf'(?:{_V6_EXCLUSIVE}|针对|面向|对)?'
_V6_LEADING_TARGET = rf'{_V6_SCOPE_PREFIX}(?P<leading>{_V6_TARGET})(?:的)?'
_V6_TRAILING_TARGET = rf'{_V6_SCOPE_PREFIX}(?P<trailing>{_V6_TARGET})(?:的)?'
_V6_NOTICE_ACTION = r'(?:继续)?(?:暂停|恢复|调整)(?:接受|办理)?'
_V6_TARGETED_CHANGE = (
    rf'(?P<leading_action>{_V6_NOTICE_ACTION}){_V6_TRAILING_TARGET}|'
    rf'{_V6_LEADING_TARGET}(?P<trailing_action>{_V6_NOTICE_ACTION})'
)
_V6_OUTSIDE_HEADING = re.compile(rf'(?:{_V6_TARGETED_CHANGE})(?P<ops>{_LARGE_OPS}){_NOTICE_END}')
_V6_GENERIC_CHANGE = re.compile(rf'(?P<action>{_V6_NOTICE_ACTION})(?P<ops>{_LARGE_OPS}){_NOTICE_END}')
_V6_RMB_CLASSES = rf'(?:[A-Z]类(?:基金)?(?:份额)?{_JOIN}){{0,9}}[A-Z]类(?:基金)?人民币(?:基金)?份额'
_V6_RMB_RESUME = (
    rf'(?:恢复(?:接受|办理)?(?:本基金的?)?(?P<trailing>{_V6_RMB_CLASSES})的?|'
    rf'(?P<leading>{_V6_RMB_CLASSES})恢复(?:接受|办理)?)'
    rf'(?P<ops>{_OPS})'
)
_V6_RMB_HEADING = re.compile(_V6_RMB_RESUME + _NOTICE_END)
_V6_RMB_RULE = re.compile(
    rf'{_OPERATIVE_START}{_EFFECTIVE_FROM}(?:本基金的?)?{_V6_RMB_RESUME}{_BUSINESS}'
    r'(?:,(?:且不设申购金额限制|不再限制申购金额|取消申购金额限制))?。'
)
_V6_ADJUST_HEADING = re.compile(rf'调整(?P<ops>大额{_OPS})业务的公告$')
_COMBINED_PURCHASE = r'申购\(含定期定额投资\)'
_COMBINED_HEADING = re.compile(rf'调整大额{_COMBINED_PURCHASE}业务的公告$')
_COMBINED_SECTIONS = '1.公告基本信息', '2.其他需要提示的事项'
_COMBINED_RMB_AMOUNT = rf'{_NUMBER}(?:\.[0-9]{{1,2}})?'
_COMBINED_FUND_TABLE = re.compile(
    rf'基金名称(?P<name>[^。;]{{1,160}}?)基金简称[^。;]{{1,160}}?基金主代码{_CODE}'
    rf'基金管理人名称[\u4e00-\u9fff]{{1,80}}?公告依据根据有关法律法规和'
    r'《(?P=name)基金合同》、《(?P=name)招募说明书》'
)
_COMBINED_MAIN_TABLE = re.compile(
    rf'限制大额申购起(?P<purchase_day>{_DAY})始日限制定期定额投(?P<dca_day>{_DAY})资起始日'
    rf'限制申购金额\(单(?P<purchase>{_TABLE_AMOUNT})调整相关业务的位:人民币元\)'
    rf'起始日、金额及原限制定期定额投(?P<dca>{_TABLE_AMOUNT})因说明资金额\(单位:人民币元\)'
    rf'限制\(大额\)申购为保证本基金的稳定运作,保护基金份额持有人利益,'
    rf'\(定期定额投资\)以及根据《[^。;]{{1,200}}?证的原因说明券投资基金[^。;]{{1,120}}?基金合同》的相关规定。'
)
_COMBINED_SHARE_TABLE = re.compile(
    rf'{_SHARE_CLASS_LABEL}(?P<names>[^。;]{{1,2048}}?){_SHARE_CODE_LABEL}'
    rf'(?P<codes>(?:{_CODE}){{2,40}})该分级基金是否限制\(大额\)申购\(含(?P<answers>是{{2,40}})定期定额投资\)'
    rf'下属分级基金的限制申购金额\(单位:(?P<purchase>(?:{_TABLE_AMOUNT}){{2,40}})人民币元\)'
    rf'下属分级基金的限制定期定额投资金(?P<dca>(?:{_TABLE_AMOUNT}){{2,40}})额\(单位:人民币元\)'
)
# The archived Huatai PDF interleaves the three name columns within each wrapped line.
_HUATAI_WRAPPED_NAMES = re.compile(
    r'(?:华泰柏瑞纳斯达){3}克100ETF发起克100ETF发起式克100ETF发起'
    r'式联接\(QDII\)([A-Z])联接\(QDII\)([A-Z])式联接\(QDII\)([A-Z])'
)
_COMBINED_RULE = re.compile(
    rf'本基金自(?P<day>{_DAY})起大额{_COMBINED_PURCHASE}业务限制金额由(?P<former>{_COMBINED_RMB_AMOUNT})元'
    rf'调整为(?P<cap>{_COMBINED_RMB_AMOUNT})元,即自(?P=day)起限制单日单个基金账户单笔或累计'
    rf'超过(?P=cap)元\(不含(?P=cap)元\)的{_COMBINED_PURCHASE}'
    rf'申请\((?P<classes>[A-Z](?:、[A-Z]){{1,39}})份额合并计算\):'
    rf'如单日单个基金账户单笔{_COMBINED_PURCHASE}本基金的金额超过(?P=cap)元\(不含(?P=cap)元\),'
    rf'对于该笔{_COMBINED_PURCHASE}申请,本公司有权拒绝;'
    rf'如单日单个基金账户多笔累计{_COMBINED_PURCHASE}本基金的金额超过(?P=cap)元\(不含(?P=cap)元\),'
    rf'对超过限额的该笔或多笔{_COMBINED_PURCHASE}申请,本公司有权拒绝。'
    rf'在本基金限制大额{_COMBINED_PURCHASE}期间,本基金的赎回等业务正常办理。'
    rf'本基金恢复办理正常{_COMBINED_PURCHASE}的具体时间将另行公告。'
)
_V6_SCOPE_CONFLICT = re.compile(r'不(?:仅|限于|适用|涉及|含)|不限|并非|除外|同时|另[对将]|更正')
_V6_REMINDER_CONFIRMATION = re.compile(
    rf'{_RULE_BOUNDARY}(?:本基金(?:管理人(?:决定)?)?|本公司(?:决定)?)'
    rf'(?:将|决定)?(?:继续|仍将|仍|目前仍)暂停(?:接受|办理)?(?:本基金的?)?'
    rf'(?P<ops>{_OPS})(?:业务)?(?:。|,(?=(?:具体)?恢复))'
)
_V6_REMINDER_FUTURE = re.compile(
    rf'(?:{_RULE_BOUNDARY}|(?<=,))(?:具体)?恢复(?:(?:接受|办理)?(?:本基金的?)?(?:(?P<ops>{_OPS})|上述)业务的?)?'
    r'(?:具体)?(?:时间|日期)(?:将|以本基金管理人)?另行公告。'
)


def _compact(text):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', text))


def _day(value):
    year, month, day = re.findall(r'[0-9]+', value)
    return date(int(year), int(month), int(day)).isoformat()


def _normalized_heading(value):
    value = re.sub(r'交易型开放式指数证券投资基金(?=(?:发起式)?联接)', 'ETF', value)
    value = re.sub(r'ETF(?:发起式联接(?:基金)?|联接(?:基金)?(?:\(发起式\)|发起式))', 'ETF联接发起式', value)
    value = value.replace('ETF联接基金', 'ETF联接')
    return re.sub(r'指数(?:型证券投资基金|证券投资基金|型基金)', '指数', value)


def _matching_heading(body, title):
    heading = re.match(r'[^。;]{1,2048}?公告', body)
    if heading and _normalized_heading(heading[0]) == _normalized_heading(title):
        return heading[0]
    return None


def _without_repeated_page_headings(text, title):
    first, *later = map(_compact, text.split('\f'))
    if not _matching_heading(first, title):
        return first + ''.join(later)
    return first + ''.join(page.removeprefix(_matching_heading(page, title) or '') for page in later)


def _verify_alternate_identity(text, body, title, parent, published):
    heading = _matching_heading(body, title)
    if not heading:
        return None
    if not _verified_fund_codes(body, parent):
        return None
    days = re.findall(rf'{_PUBLICATION_LABEL}:?({_PUBLICATION_DAY})', body)
    if len(days) != len(re.findall(_PUBLICATION_LABEL, body)):
        return None
    footer = _PUBLICATION_FOOTER.search(unicodedata.normalize('NFKC', text))
    if footer:
        days.append(footer[1])
    try:
        if {_day(day) for day in days} == {published}:
            return heading
    except ValueError:
        return None
    return None


def _verified_fund_codes(body, parent):
    codes = re.findall(rf'(?:{_FUND_CODE_LABEL}):?({_CODE})(?![0-9])', body)
    return set(codes) == {parent} and len(codes) == len(re.findall(_FUND_CODE_LABEL, body))


def _amount_wan(value):
    whole, _, fraction = value.removesuffix('万元').replace(',', '').partition('.')
    amount = Decimal(int(whole) * 10_000 + int(fraction.ljust(2, '0')) * 100)
    if not 0 < amount < 10**15:
        raise ValueError('Out of range cap')
    return amount


def _operations(value):
    operations = []
    if '申购' in value:
        operations.append('PURCHASE')
    if '定期定额投资' in value or '定投' in value:
        operations.append('DCA')
    if '转换转入' in value:
        operations.append('TRANSFER_IN')
    return tuple(operations)


def _scoped_operations(value):
    return {(operation, bool(large)) for large, name in re.findall(rf'(大额)?({_OP})', value)
            for operation in _operations(name)}


def _events(codes, operations, *, effect, day, end=None, capacity=None, customer='ALL', channel='ALL', previous=None):
    return [dict(share_code=code, operation=operation, customer=customer, channel=channel, effect=effect,
                 effective_date=day, end_date=end,
                 limit=format(capacity, 'f') if capacity is not None else None,
                 inclusive=True if capacity is not None else None,
                 aggregation='DAILY_ACCOUNT_SHARE' if capacity is not None else None,
                 previous_effective_date=previous)
            for code in sorted(codes) for operation in operations]


def _one(pattern, body):
    matches = tuple(re.finditer(pattern, body))
    if len(matches) != 1:
        raise ValueError('Missing or conflicting assertions')
    return matches[0]


def _validate_dated_changes(body, *clauses):
    if any(not any(clause.start() <= change.start() < clause.end() for clause in clauses)
           for change in _DATED_CHANGE.finditer(body)):
        raise ValueError('An additional business change needs review')


def _validate_remaining_operations(body, title, *clauses):
    remaining = body.removeprefix(title)
    for clause in clauses:
        remaining = remaining.replace(clause[0], '', 1)
    if _operations(remaining) or _UNEXPLAINED_LIMIT.search(remaining):
        raise ValueError('An additional operation or limit needs review')


def _share_classes_match(value, expected):
    if not all(re.fullmatch(r'[A-Z]', kind) for kind in expected):
        return False
    cells = re.split(_SEPARATOR, value)
    if len(cells) == 1:
        # A compact PDF row can repeat the same fund name before each class.
        first, *rest = expected
        pattern = rf'(?P<name>{_CLASS_NAME}){first}{_CLASS_SUFFIX}'
        pattern += ''.join(rf'(?P=name){kind}{_CLASS_SUFFIX}' for kind in rest)
        return re.fullmatch(pattern, value) is not None
    matches = [re.fullmatch(rf'({_CLASS_NAME})([A-Z]){_CLASS_SUFFIX}', cell) for cell in cells]
    return (all(matches) and [match[2] for match in matches] == expected
            and len({_normalized_heading(match[1]) for match in matches}) == 1)


def _verify_share_table(body, shares, action, operations, *, extended=False, dividend=False):
    row_end = _TABLE_ROW_END
    if extended:
        row_end = r'(?=。?(?:下属分级基金的限制|2[.、]其他需要提示的事项|本基金(?:管理人)?(?:原)?决定自))'
        table = _one(rf'{_SHARE_CODE_LABEL}:?(?P<codes>{_CODE}(?:{_SEPARATOR}?{_CODE}){{0,39}})'
                     rf'。?该分级基金是否{action}:?(?P<approval>[^。;]{{1,160}}?){row_end}', body)
        if len(re.findall(_SHARE_CODE_LABEL, body)) != 1:
            raise ValueError('More than one share code row')
    else:
        table = _one(rf'下属分级基金的交易代码(?P<codes>(?:{_CODE}){{1,40}})该分级基金是否{action}'
                     rf'(?P<approval>[^。;]{{1,160}}?){row_end}', body)
    codes = re.findall(_CODE, table['codes'])
    # PDF layout extraction can put the numeric cells in the middle of a label
    # when the label spans multiple lines. Check both parts before using either.
    answers = _one(rf'[是否](?:{_SEPARATOR}?[是否])*' if extended else r'[是否]+', table['approval'])
    approval_label = table['approval'][:answers.start()] + table['approval'][answers.end():]
    if extended:
        approval_label = approval_label.removesuffix(':')
    approval = re.sub(_SEPARATOR, '', answers[0]) if extended else answers[0]
    ops = _DIVIDEND_OPS if dividend else _OPS
    if (len(codes) != len(set(codes)) or set(codes) != set(shares)
            or not re.fullmatch(rf'{ops}(?:业务)?', approval_label)
            or _operations(approval_label) != operations or approval != '是' * len(codes)):
        raise ValueError('Shares or scope differ in the document table')
    if extended and re.search(_SHARE_CLASS_LABEL, body):
        classes = _one(rf'{_SHARE_CLASS_LABEL}:?(?P<cells>[^。;:]{{1,2048}}?)。?(?={_SHARE_CODE_LABEL})', body)['cells']
        if not _share_classes_match(classes, [shares[code] for code in codes]):
            raise ValueError('Share class names and codes do not match in order')
    return codes, table


def _validate_table_date(body, label, expected):
    dates = {_day(match) for match in re.findall(rf'{label}大额申购(?:起始日|恢复日|日期|日):?({_DAY})', body)}
    if dates and dates != {expected}:
        raise ValueError('Table and operative dates differ')


def _parent_or_share_table(body, title, shares, action, operations, *, amount_rows=False):
    if re.search(_SHARE_CODE_LABEL, body):
        _, table = _verify_share_table(body, shares, action, operations, extended=True)
        remainder = body[:table.start()] + body[table.end():]
        if re.search(_SHARE_CLASS_LABEL, remainder):
            classes = _one(rf'{_SHARE_CLASS_LABEL}:?[^。;:]{{1,2048}}?。?(?={_SHARE_CODE_LABEL})', body)
            remainder = remainder.replace(classes[0], '', 1)
        if amount_rows:
            remainder = _CAP_ROW.sub('', remainder)
    else:
        table = None
        remainder = body
    if _SHARE_QUALIFIER.search(title) or _SHARE_QUALIFIER.search(remainder):
        raise ValueError('Unresolved share scope')
    return table


def _large_cap(body, heading, shares, published, *, expanded=False, extended=False, updated=False):
    verb, operation_text = heading.group('verb', 'ops')
    operations = _operations(operation_text)
    if _PARTIAL_QUALIFIER.search(body) or '直销渠道' in body or '个人投资者' in body:
        raise ValueError('Unresolved audience or channel')
    temporary = verb == '暂停及恢复'
    action = r'暂停(?:及恢复)?大额' if temporary else f'{verb}大额'
    if updated:
        table = _parent_or_share_table(body, heading.string, shares, action, operations, amount_rows=verb != '恢复')
        codes = re.findall(_CODE, table['codes']) if table else shares
    else:
        codes, table = _verify_share_table(body, shares, action, operations, extended=extended)

    removal = _RESUME_CAP_RULE if updated else _REMOVAL_CLAUSE
    clause = _one(removal if verb == '恢复' else _LIMIT_CLAUSE, body)
    effective, capacity = _day(clause['day']), _amount_wan(clause['cap'])
    if _amount_wan(clause['excluded']) != capacity or _operations(clause['ops']) != operations:
        raise ValueError('Scope or threshold is inconsistent')
    if expanded:
        _validate_table_date(body, '恢复' if verb == '恢复' else '暂停', effective)
    if verb != '恢复':
        permitted = _one(_PERMITTED_CLAUSE, body)
        if (_day(permitted['day']) != effective or _operations(permitted['ops']) != operations
                or any(_amount_wan(permitted[key]) != capacity for key in ('cap', 'included'))):
            raise ValueError('The permitted amount contradicts the restriction')
        if table or not updated:
            _validate_amount_cells(body, codes, operations, capacity)
        elif re.search(r'限制(?:申购|转换转入|大额定期定额投资)金额', body):
            raise ValueError('Unverified amount table')
        if not temporary:
            _validate_dated_changes(body, clause)
            if updated and not table:
                _validate_remaining_operations(body, heading.string, clause, permitted)
            return _events(codes, operations, effect='LIMITED', day=effective, capacity=capacity)
        resume = _one(_REMOVAL_CLAUSE, body)
        resumed = _day(resume['day'])
        if (resumed <= effective or _operations(resume['ops']) != operations
                or any(_amount_wan(resume[key]) != capacity for key in ('cap', 'excluded'))):
            raise ValueError('The resumption does not identify the same temporary cap')
        _validate_table_date(body, '恢复', resumed)
        _validate_dated_changes(body, clause, resume)
        if updated and not table:
            _validate_remaining_operations(body, heading.string, clause, permitted, resume)
        end = (date.fromisoformat(resumed) - timedelta(days=1)).isoformat()
        return _events(codes, operations, effect='LIMITED', day=effective, end=end, capacity=capacity)

    previous = _one(_PREVIOUS_CLAUSE, body)
    started = _day(previous['day'])
    if (started >= effective or started > published or _operations(previous['ops']) != operations
            or any(_amount_wan(previous[key]) != capacity for key in ('cap', 'excluded'))):
        raise ValueError('The notice does not identify the same earlier cap')
    _validate_dated_changes(body, previous, clause)
    if updated and not table:
        _validate_remaining_operations(body, heading.string, previous, clause)
    return _events(codes, operations, effect='LIMIT_REMOVED', day=effective, capacity=capacity, previous=started)


def _validate_amount_cells(body, codes, operations, capacity):
    rows = _CAP_ROW.findall(body)
    expected = set(operations)
    for row in rows:
        amounts = re.findall(_TABLE_AMOUNT, row)
        label = re.sub(_TABLE_AMOUNT, '', row).replace('(单位:元)', '', 1)
        matching = [operation for operation in expected if label in _AMOUNT_LABELS[operation]]
        if (len(matching) != 1 or len(amounts) != len(codes)
                or row.count('(单位:元)') != 1
                or any(Decimal(value.replace(',', '')) != capacity for value in amounts)):
            raise ValueError('The per-share amount contradicts the operative clause')
        expected.remove(matching[0])
    if expected:
        raise ValueError('A required per-operation amount is absent')


def _simple_rule(body, title, parent, shares, *, expanded=False, extended=False, updated=False, personal_resume=False):
    if _PARTIAL_QUALIFIER.search(body) or (not expanded and set(shares) != {parent}):
        raise ValueError('Unresolved share or customer scope')
    if updated:
        clause = _one(_CURRENT_SIMPLE_RULE, body.removeprefix(title))
    else:
        clause = _one(_EXPANDED_SIMPLE_CLAUSE if expanded else _SIMPLE_CLAUSE, body)
    effective = _day(clause['start'])
    end = _day(clause['end']) if clause['end'] else None
    operations = _operations(clause['ops'])
    if (clause['verb'] not in title or _operations(title) != operations or (end and end < effective)
            or ('个人投资者' in body and not clause['customer']) or ('直销渠道' in body and not clause['channel'])):
        raise ValueError('Timing or scope is inconsistent')
    if expanded:
        remaining = body.removeprefix(title).replace(clause[0], '', 1)
        if (re.search(r'大额(?:申购|定期定额|转换转入)|暂停及恢复|更正|补充公告|[A-Z]类(?:基金)?份额', title)
                or _UNSCOPED_RULE.search(remaining)):
            raise ValueError('Simple rule does not explain the other advertised changes')
        if clause['verb'] == '恢复' and re.search(r'限额|金额限制|不得超过|累计申购金额|申购金额上限', remaining):
            raise ValueError('Resumption contains an unresolved threshold')
    effect = 'SUSPENDED'
    if clause['verb'] == '恢复':
        if not personal_resume and (operations != ('PURCHASE',) or not clause['open']):
            raise ValueError('Complete operation-specific resumption is not stated')
        effect = 'OPEN'
    elif clause['open']:
        raise ValueError('The suspension contains an unrestricted operation')
    if updated:
        table = _parent_or_share_table(body, title, shares, clause['verb'], operations)
        if personal_resume or (not table and set(shares) != {parent}):
            heading = _GENERAL_HEADING.search(title)
            if not heading or heading['verb'] != clause['verb'] or _operations(title[:heading.start()]):
                raise ValueError('A parent-level rule needs a matching operation in the heading')
            _validate_remaining_operations(body, title, clause, *((table,) if table else ()))
    elif set(shares) != {parent} or extended and re.search(_SHARE_CODE_LABEL, body):
        _verify_share_table(body, shares, clause['verb'], operations, extended=extended)
    _validate_dated_changes(body.removeprefix(title) if updated else body, clause)
    return _events(shares, operations, effect=effect, day=effective, end=end,
                   customer='PERSONAL' if clause['customer'] else 'ALL',
                   channel='MANAGER_OWN_DIRECT' if clause['channel'] else 'ALL')


def _scope_values(match):
    audience, sales = match.group('audience', 'sales') if match else (None, None)
    customer = 'PERSONAL' if re.fullmatch(_PERSONAL, audience or '') else 'ALL'
    channel = 'MANAGER_OWN_DIRECT' if re.fullmatch(_DIRECT, sales or '') else 'ALL'
    return customer if audience else None, channel if sales else None


class _UnresolvedScope(ValueError):
    pass


def _resolve_scope(body, title):
    # Remove only verified scope phrases, then send the resulting rule through
    # the existing operation, share, date and amount checks.
    heading = _SCOPED_HEADING.search(title)
    title_scope = _scope_values(heading)
    unscoped_title = title
    if any(title_scope):
        unscoped_title = title[:heading.start()] + heading['verb'] + heading['rule']

    has_heading = body.startswith(title)
    operative = body.removeprefix(title)
    scope = [set(), set()]

    def record(match):
        explicit = _scope_values(match)
        for values, value in zip(scope, explicit, strict=True):
            if value:
                values.add(value)
        return any(explicit)

    def remove_statement(match):
        record(match)
        return ''

    def remove_clause_scope(match):
        if not record(match):
            return match[0]
        start = match.start('verb') - match.start() + len(match['verb'])
        return match[0][:start] + match['ops'] + (match['open'] or '') + '。'

    operative = _SCOPE_STATEMENT.sub(remove_statement, _SALES_CONTACT.sub('', operative))
    operative = _SCOPED_RULE.sub(remove_clause_scope, operative)
    if (_SCOPE_WORDS.search(unscoped_title) or _SCOPE_WORDS.search(operative)
            or any(len(values) > 1 or expected and values != {expected}
                   for values, expected in zip(scope, title_scope, strict=True))):
        raise _UnresolvedScope
    customer, channel = (next(iter(values), 'ALL') for values in scope)
    return (unscoped_title + operative if has_heading else operative,
            unscoped_title, customer, channel)


def _continuing_suspension(body, title, parent, shares, published, *, resolved_scope=False):
    if set(shares) != {parent} or _PARTIAL_QUALIFIER.search(body) or '直销渠道' in body or '个人投资者' in body:
        raise ValueError('Unresolved audience or share scope')
    previous = (_one(_CONTINUING_HISTORY, body) if resolved_scope else
                _one(rf'基金代码:{parent}\)自(?P<start>{_DAY})起暂停(?P<ops>{_OPS})业务。', body))
    if resolved_scope and previous['code'] != parent:
        raise ValueError('Continuing notice refers to a different fund')
    continuing = _one(rf'本基金继续暂停(?P<ops>{_OPS})业务。', body)
    footer = _one(rf'(?P<day>{_DAY})$', body)
    start = _day(previous['start'])
    operations = _operations(continuing['ops'])
    if (_day(footer['day']) != published or start > published
            or _operations(previous['ops']) != operations or _operations(title) != operations):
        raise ValueError('Original date, current confirmation or scope differs')
    _validate_dated_changes(body, previous)
    return _events(shares, operations, effect='SUSPENDED', day=start)


def _dividend_suspension(body, heading, parent, shares):
    operations = _operations(heading['ops'])
    if not operations:
        raise ValueError('No monitored operations in the dividend notice')
    if set(shares) != {parent} or re.search(_SHARE_CODE_LABEL, body):
        _, table = _verify_share_table(body, shares, _DIVIDEND_ACTION, operations, extended=True, dividend=True)
        body = body[:table.start()] + body[table.end():]

    body = body.replace('暂停相关业务的起始日及原因说明', '').replace('恢复相关业务的日期及原因说明', '')
    ex_dates = set()
    dates = {'暂停': {}, '恢复': {}}
    for cell in _DIVIDEND_DATE.finditer(body):
        day = _day(cell['day'])
        if cell['verb']:
            for operation in _operations(cell['op']):
                dates[cell['verb']].setdefault(operation, set()).add(day)
        else:
            ex_dates.add(day)
    body = _DIVIDEND_DATE.sub('', body)
    clause = _DIVIDEND_CLAUSES.search(body)
    if clause:
        start, resume = _day(clause['start']), _day(clause['resume'])
        if (_operations(clause['suspended']) != operations
                or clause['resumed'] and _operations(clause['resumed']) != operations):
            raise ValueError('Dividend suspension and resumption cover different operations')
        if clause['ex']:
            ex_dates.add(start)
        body = body[:clause.start()] + body[clause.end():]
    else:
        for columns in dates.values():
            if set(columns) != set(operations) or len(set.union(*columns.values())) != 1:
                raise ValueError('Dividend dates do not cover all operations')
        start, = dates['暂停'][operations[0]]
        resume, = dates['恢复'][operations[0]]

    for verb, expected in (('暂停', start), ('恢复', resume)):
        if any(operation not in operations or values != {expected} for operation, values in dates[verb].items()):
            raise ValueError('Dividend date cells differ from the operative dates')
    if (ex_dates != {start} or resume <= start or _operations(body)
            or _DIVIDEND_OTHER_RULE.search(body) or _PARTIAL_QUALIFIER.search(body)):
        raise ValueError('Dividend suspension duration or scope is unresolved')
    end = (date.fromisoformat(resume) - timedelta(days=1)).isoformat()
    return _events(shares, operations, effect='SUSPENDED', day=start, end=end)


def _adjust_cap(body, title, heading, shares, *, v6=False):
    operative = body.removeprefix(title)
    clause = _one(_V6_ADJUST_RULE if v6 else _ADJUST_RULE, operative)
    operations = _operations(clause['ops'])

    def amount(value):
        return _amount_wan(value) if value.endswith('万元') else Decimal(value.removesuffix('元').replace(',', ''))

    capacity = amount(clause['cap'])
    if (operations != _operations(heading['ops']) or _operations(title[:heading.start()])
            or (len(operations) > 1 and not clause['separate'] and not (
                v6 and re.fullmatch(r'(?:大额)?申购\(含定期定额投资\)', clause['ops'])))
            or not 0 < capacity < 10**15 or (clause['included'] and amount(clause['included']) != capacity)):
        raise ValueError('Adjusted cap does not match the heading or the inclusive amount')
    table = _parent_or_share_table(body, title, shares, '调整(?:大额)?', operations)
    _validate_dated_changes(operative, clause)
    _validate_remaining_operations(operative, '', clause, *((table,) if table else ()))
    return _events(shares, operations, effect='LIMITED', day=_day(clause['day']), capacity=capacity)


def _combined_cap(text, title, shares, published):
    heading = _COMBINED_HEADING.search(title)
    if not heading or _operations(title[:heading.start()]) or _SHARE_QUALIFIER.search(title):
        raise ValueError('Unverified joint limit heading')
    pages = [page for raw in text.split('\f') if (page := _compact(raw))]
    parts = []
    for number, page in enumerate(pages, start=1):
        page_heading = _matching_heading(page, title)
        folio = f'第{number}页共{len(pages)}页'
        if not page_heading or (len(pages) > 1 and not page.endswith(folio)):
            raise ValueError('Unverified joint limit page heading or number')
        parts.append(page.removeprefix(page_heading).removesuffix(folio))
    footer = re.search(rf'{_DAY}[。.]?$', parts[-1])
    if not footer or _day(footer[0]) != published:
        raise ValueError('Joint limit publication footer differs')
    body = ''.join(parts).removeprefix(title)
    cover, basic, operative = body.partition(_COMBINED_SECTIONS[0])
    table, notes, operative = operative.partition(_COMBINED_SECTIONS[1])
    if (not basic or not notes or not re.fullmatch(rf'公告送出日期:?{_DAY}[。]?', cover)):
        raise ValueError('Unverified joint limit table layout')
    main = _one(_COMBINED_MAIN_TABLE, table)
    fund = _COMBINED_FUND_TABLE.fullmatch(table[:main.start()])
    classes = _COMBINED_SHARE_TABLE.fullmatch(table[main.end():])
    rule = _COMBINED_RULE.match(operative)
    if not fund or fund['name'] != title[:heading.start()] or not classes or not rule:
        raise ValueError('Unverified joint limit operative rule or share table')
    remainder = operative[rule.end():]
    if (_operations(remainder) or _UNEXPLAINED_CHANGE.search(remainder) or _SCOPE_WORDS.search(title + body)
            or _PARTIAL_QUALIFIER.search(title + body) or _SHARE_QUALIFIER.search(remainder)):
        raise ValueError('Additional scope or limit needs review')

    codes = re.findall(_CODE, classes['codes'])
    if len(codes) != len(set(codes)) or not set(codes) <= shares.keys():
        raise ValueError('Joint limit does not cover the exact reviewed share codes')
    kinds = [shares[code] for code in codes]
    operative_kinds = rule['classes'].split('、')
    names = _HUATAI_WRAPPED_NAMES.fullmatch(classes['names'])
    if (len(kinds) != len(operative_kinds) or len(set(kinds)) != len(kinds) or set(kinds) != set(operative_kinds)
            or classes['answers'] != '是' * len(codes)
            or (list(names.groups()) != kinds if names else not _share_classes_match(classes['names'], kinds))):
        raise ValueError('Joint limit and exact share classes disagree')
    effective = _day(rule['day'])
    capacity = Decimal(rule['cap'].replace(',', ''))
    if (not 0 < capacity < 10**15 or Decimal(rule['former'].replace(',', '')) <= 0
            or any(_day(main[key]) != effective for key in ('purchase_day', 'dca_day'))):
        raise ValueError('Unverified joint limit date or amount')
    for operation in ('purchase', 'dca'):
        amounts = re.findall(_TABLE_AMOUNT, classes[operation])
        if (len(amounts) != len(codes)
                or any(Decimal(cell.replace(',', '')) != capacity for cell in [main[operation], *amounts])):
            raise ValueError('Joint limit and tabulated amounts disagree')
    events = _events(codes, ('PURCHASE', 'DCA'), effect='LIMITED', day=effective, capacity=capacity)
    return [dict(event, aggregation=COMBINED_AGGREGATION, aggregation_codes=sorted(codes)) for event in events]


def _updated_continuing_suspension(body, title, heading, parent, shares, published, *, v6=False):
    operative = body.removeprefix(title)
    history = tuple(_REMINDER_HISTORY.finditer(operative))
    if len(history) > 1:
        raise ValueError('Conflicting suspension history')
    continuing = _one(_V6_REMINDER_CONFIRMATION if v6 else _REMINDER_CONFIRMATION, operative)
    future = (_V6_REMINDER_FUTURE if v6 else _REMINDER_FUTURE).search(operative)
    operations = _operations(heading['ops'])
    # An explicit current status establishes a lower bound at publication when the original start is absent.
    start = published
    if history:
        previous, = history
        start = _day(previous['day'])
        if (previous['code'] not in (None, parent) or start > published or previous.start() >= continuing.start()
                or operations != _operations(previous['ops'])):
            raise ValueError('Original date or scope differs')
    if (operations != _operations(continuing['ops']) or future
            and (future.start() <= continuing.start() or future['ops'] and operations != _operations(future['ops']))):
        raise ValueError('Original date, confirmation or scope differs')
    table = _parent_or_share_table(body, title, shares, '暂停', operations)
    _validate_dated_changes(operative, *history)
    _validate_remaining_operations(operative, '', continuing, *history, *(match for match in (future, table) if match))
    return _events(shares, operations, effect='SUSPENDED', day=start)


def _v6_target(value, shares):
    if re.fullmatch(_AUDIENCE, value):
        return ('OUTSIDE_PERSONAL_INVESTOR_SCOPE', None)
    if '美元' in value:
        return ('OUTSIDE_CNY_QUERY_SCOPE', 'USD')
    kind = value[0]
    if kind not in shares.values() and all(re.fullmatch(r'[A-Z]', item) for item in shares.values()):
        return ('OUTSIDE_CNY_QUERY_SCOPE', kind)
    return None


def _v6_outside_scope(body, title, shares):
    operative = body.removeprefix(title)
    heading = _V6_OUTSIDE_HEADING.search(title)
    statement = _V6_OUTSIDE_STATEMENT.search(operative)
    declared = _v6_target(statement['scope'], shares) if statement else None
    if heading:
        target = _v6_target(heading['leading'] or heading['trailing'], shares)
        action = heading['leading_action'] or heading['trailing_action']
    else:
        target = declared
        heading = _V6_GENERIC_CHANGE.search(title)
        action = heading['action'] if heading else None
    if not target or not heading or (statement and declared != target):
        return None
    prefix = title[:heading.start()]
    if (_operations(prefix) or _SHARE_QUALIFIER.search(prefix) or _SCOPE_WORDS.search(prefix)
            or re.search(r'[A-Z][、,/及和与]$', prefix)):
        return None

    def same_scope(value):
        return _v6_target(value, shares) == target

    if any(not same_scope(match['scope']) for match in _V6_OUTSIDE_STATEMENT.finditer(operative)):
        return None
    operative = _V6_OUTSIDE_STATEMENT.sub('', operative)
    confirmed = declared is not None
    operations = set(_operations(heading['ops']))
    verb = re.search('暂停|恢复|调整', action)[0]
    for sentence in re.split(r'[。;]', operative):
        if _PERSONAL_UNCHANGED.fullmatch(sentence):
            continue
        targets = tuple(re.finditer(_V6_TARGET, sentence))
        remainder = re.sub(_V6_TARGET, '', sentence)
        if (any(not same_scope(match[0]) for match in targets) or targets and _V6_SCOPE_CONFLICT.search(remainder)
                or _SHARE_QUALIFIER.search(remainder) or _SCOPE_WORDS.search(remainder)):
            return None
        if _UNEXPLAINED_CHANGE.search(remainder) and _operations(remainder):
            verbs = {m[0] for m in re.finditer('暂停|恢复|开放|调整|停止|取消', remainder)}
            if (not targets and not declared or not set(_operations(remainder)) <= operations
                    or (verbs and verbs != {verb})
                    or _V6_SCOPE_CONFLICT.search(remainder)):
                return None
            days = re.findall(_DAY, remainder)
            for day in days:
                _day(day)
            if targets:
                # A title-bound exception needs corroboration in a dated
                # operative clause, or an explicit whole-notice scope statement.
                if not days or set(re.findall('暂停|恢复|调整', remainder)) != {verb}:
                    return None
                confirmed = True
    return target[0] if confirmed else None


def _v6_rmb_resumption(body, title, heading, shares):
    operative = body.removeprefix(title)
    clause = _one(_V6_RMB_RULE, operative)
    title_kinds = re.findall(r'([A-Z])类', heading['leading'] or heading['trailing'])
    body_kinds = re.findall(r'([A-Z])类', clause['leading'] or clause['trailing'])
    operations = _operations(heading['ops'])
    prefix = title[:heading.start()]
    remaining = operative[:clause.start()] + operative[clause.end():]
    if (len(set(title_kinds)) != len(title_kinds) or sorted(title_kinds) != sorted(body_kinds)
            or operations != _operations(clause['ops']) or _operations(prefix)
            or _SHARE_QUALIFIER.search(prefix) or _SHARE_QUALIFIER.search(remaining)):
        raise ValueError('Unresolved RMB share or operation scope')
    codes = [code for code, kind in shares.items() if kind in title_kinds]
    if not codes or len(codes) != len({shares[code] for code in codes}):
        raise ValueError('Ambiguous monitored RMB share codes')
    _validate_dated_changes(operative, clause)
    _validate_remaining_operations(operative, '', clause)
    return _events(codes, operations, effect='OPEN', day=_day(clause['day']))


def _untracked_share_only(body, title, shares):
    heading = _CLASS_NOTICE.search(title)
    if not heading or not all(re.fullmatch(r'[A-Z]', kind) for kind in shares.values()):
        return False
    kind = heading['leading_class'] or heading['trailing_class']
    if kind in shares.values():
        return False
    prefix = title[:heading.start()]
    if (_operations(prefix) or _SHARE_QUALIFIER.search(prefix) or _SCOPE_WORDS.search(prefix)
            or re.search(r'[A-Z][、,/及和与]$', prefix)):
        raise ValueError('Mixed share scope in the heading')
    operative = body.removeprefix(title)
    clause = _one(_CLASS_RULE, operative)
    _day(clause['day'])
    if ((clause['leading_class'] or clause['trailing_class']) != kind
            or (clause['leading_action'] or clause['trailing_action']) != (heading['leading_action'] or heading['trailing_action'])
            or _scoped_operations(clause['ops']) != _scoped_operations(heading['ops'])):
        raise ValueError('The share class, action or operations do not match')
    remaining = operative[:clause.start()] + operative[clause.end():]
    if _SHARE_QUALIFIER.search(remaining) or _SCOPE_WORDS.search(remaining):
        raise ValueError('Mixed share scope in the body')
    _validate_dated_changes(operative, clause)
    _validate_remaining_operations(operative, '', clause)
    return True


def relevant_title(title):
    title = _compact(title)
    return bool(_operations(title) or re.search(r'限额|暂停.*交易|恢复.*交易|更正|补充公告', title))


def _institution_only(body, title, parent, published_on, main_codes, source_days, *, resolved_scope=False, updated=False):
    operative = body.removeprefix(title)
    heading = (_INSTITUTIONAL_NOTICE.search(title) if updated else None) or _INVESTOR_HEADING.search(title)
    investor_clause = _INSTITUTIONAL_CHANGE if updated else _INVESTOR_CLAUSE
    scope = _INVESTOR_SCOPE.search(operative)
    if resolved_scope and not scope:
        scope = _INSTITUTION_SCOPE.search(operative)
    cancellation = _INVESTOR_LIMIT_REMOVAL.search(operative)
    if (not (heading or scope or cancellation or resolved_scope and investor_clause.search(operative))
            or _PERSONAL_CLAUSE.search(title) or resolved_scope and re.search(_ALL_INVESTORS, title)):
        return False
    heading = heading or _GENERAL_HEADING.search(title)
    if (not heading or _operations(title[:heading.start()])
            or re.search(r'(?:暂停|恢复)(?:及|和|并)(?:暂停|恢复)', title)):
        return False
    if not updated:
        codes = main_codes or re.findall(rf'(?<!主)基金代码:?({_CODE})(?![0-9])', body)
        days = source_days or re.findall(rf'({_DAY})[。.]?(?:第[0-9]+页共[0-9]+页)?$', body)
        if ((codes and set(codes) != {parent}) or any(_day(day) != published_on for day in days)
                or (not codes or not days) and not body.startswith(title)):
            return False
    if cancellation:
        clause = _one(_INVESTOR_LIMIT_REMOVAL, operative)
        verb = '恢复'
        if clause['resumed_ops'] and _operations(clause['resumed_ops']) != _operations(clause['ops']):
            return False
    else:
        clause = _one(_SCOPED_GENERIC_CLAUSE if scope and not investor_clause.search(operative)
                      else investor_clause, operative)
        verb = clause['verb']
    _day(clause['day'])
    if (heading['verb'] and heading['verb'] != verb
            or _operations(heading['ops']) != _operations(clause['ops'])):
        return False
    _validate_dated_changes(operative, clause)
    remaining = operative[:clause.start()] + operative[clause.end():]
    if resolved_scope and re.search(_ALL_INVESTORS, remaining):
        return False

    def personal_unchanged(sentence):
        return (_PERSONAL_UNCHANGED.fullmatch(sentence)
                or (sentence.endswith(('不受影响', '不受本公告影响', '正常办理'))
                    and not re.search(r'暂停|恢复|限额|限制|除外', sentence)))

    return not _UNSCOPED_RULE.search(remaining) and all(
        personal_unchanged(sentence) if _PERSONAL_CLAUSE.search(sentence)
        else not (updated and _operations(sentence) and _UNEXPLAINED_CHANGE.search(sentence))
        for sentence in re.split(r'[。;,]', remaining))


_BOSERA_HOLIDAY = '博时标普500ETF联接2026年境外主要市场节假日暂停申购、赎回等交易类业务公告'


def _bosera_holiday_only(text, body, title, shares, published):
    """A calendar closure expires on the next open day. It cannot lift an existing cap."""
    heading = _matching_heading(body, title)
    cny = {'050025': 'A', '006075': 'C', '018738': 'E'}
    usd = {'013425': 'A', '013499': 'C'}
    if (not heading or {code: kind for code, kind in shares.items() if code not in usd} != cny
            or any(code in shares and shares[code] != kind for code, kind in usd.items())
            or len(re.findall(_PUBLICATION_LABEL, body)) != 1 or '基金主代码' in body):
        return False
    stamp = re.match(rf'公告送出日期:?({_DAY})', body[len(heading):])
    footer = _PUBLICATION_FOOTER.search(unicodedata.normalize('NFKC', text))
    if (not stamp or _day(stamp[1]) != published or not published.startswith('2026-')
            or footer and _day(footer[1]) != published):
        return False
    content = body[len(heading) + stamp.end():]
    resume = '并自下列节假日的下一开放日恢复本基金的上述业务'
    caveat = '如本基金因其他原因暂停申购、赎回或有其他交易状态限制的,具体业务办理以相关公告为准'
    if content.count(resume) != 1 or content.count(caveat) != 1 or '基金代码' in content:
        return False
    before, remainder = content.split(resume)
    table, separator, notes = remainder.partition(caveat)
    if not separator:
        return False
    # Nested currency parentheses distinguish CNY classes from USD classes.
    opening = before.split('。', 1)[0]
    expected_fields = {(kind, '人民币', code) for code, kind in cny.items()}
    expected_fields.update((kind, '美元现汇', code) for code, kind in usd.items())
    expected_fields.add(('T', '人民币', '031837'))
    fields = re.findall(r'([A-Z])类份额\(([^()]{1,12})\):([0-9]{6})(?![0-9])', opening)
    if (set(fields) != expected_fields or opening.count('类份额(') != len(expected_fields)
            or any(content.count(code) != 1 for _, _, code in expected_fields)):
        return False
    # Exclude the contract's conditional closure language, not a second operative rule.
    before = before.replace('因节假日而暂停交易,基金管理人可以暂停本基金的申购赎回等业务', '')
    if (not re.search(r'2026年境外主要市场节假日暂停本基金的申购、赎回[^。]{0,100},$', before)
            or before.count('暂停') != 1 or '恢复' in before
            or re.search(r'暂停|恢复|申购|赎回|定投|转换转入', table + notes)
            or re.search(r'限额|大额|上限|限购|限制|累计|单日|每[日笔]|[0-9]元', before + table + notes)):
        return False
    # Compact PDF columns can join the numeric month and day (1 19 -> 119).
    expected = [(1, 19), (4, 3), (5, 25), (7, 3), (9, 7), (11, 26), (12, 25)]
    if '月份日期' in table:
        return re.findall(r'[0-9]+', table) == [f'{month}{day}' for month, day in expected]
    return re.findall(r'[0-9]+月[0-9]+日|[0-9]+', table) == [f'{month}月{day}日' for month, day in expected]


def parse_notice(text, *, title, parent, shares, published_on, parser_version=PARSER_VERSION):
    """Read exact share-level monitoring evidence from a catalog-bound notice body."""
    def result(disposition, reason, events=()):
        return dict(disposition=disposition, reason=reason, events=list(events))

    if (parser_version not in REPLAY_PARSER_VERSIONS
            or not isinstance(text, str) or len(text) > 200_000 or not isinstance(title, str) or not 0 < len(title) <= 2048
            or not isinstance(parent, str) or not re.fullmatch(_CODE, parent)
            or not isinstance(shares, Mapping) or not 1 <= len(shares) <= 40
            or any(not isinstance(code, str) or not re.fullmatch(_CODE, code)
                   or not isinstance(kind, str) or not 0 < len(kind) <= 64 for code, kind in shares.items())
            or not isinstance(published_on, str) or not re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}', published_on)):
        return result('PENDING', 'INVALID_NOTICE_INPUT')
    try:
        date.fromisoformat(published_on)
    except ValueError:
        return result('PENDING', 'INVALID_NOTICE_INPUT')

    body, title = _compact(text), _compact(title)
    expanded = parser_version != LEGACY_PARSER_VERSION
    v6 = parser_version in (NOTICE_V6, NOTICE_V6_1, NOTICE_V7)
    if v6 and '\f' in text:
        body = _without_repeated_page_headings(text, title)
    updated = v6 or parser_version == NOTICE_V5
    resolved_scope = updated or parser_version == CUSTOMER_SCOPE_PARSER_VERSION
    extended = resolved_scope or parser_version == DIVIDEND_PARSER_VERSION
    if extended:
        body, title = (value.replace('定期定额申购', '定期定额投资') for value in (body, title))
    if expanded:
        inclusion = r'申购\(含(转换转入(?:、|及|和)定期定额投资|定期定额投资(?:、|及|和)转换转入)\)'
        body, title = (re.sub(inclusion, r'申购、\1', value) for value in (body, title))
    relevant = relevant_title(title)
    fee_heading = _FEE_ONLY_HEADING.search(title)
    if not relevant or (fee_heading and not _operations(title[:fee_heading.start()])):
        return result('IRRELEVANT', 'NO_PERSONAL_PURCHASE_RULE_CHANGE')
    if not _operations(title) and re.search(r'更正|补充公告', title):
        if _operations(body) or re.search(r'限额|暂停.*交易|恢复.*交易', body):
            return result('PENDING', 'NOTICE_CORRECTION_SCOPE_UNVERIFIED')
        return result('IRRELEVANT', 'NO_PERSONAL_PURCHASE_RULE_CHANGE')

    try:
        if parser_version == NOTICE_V6_1 and parent == '050025' and _normalized_heading(title) == _BOSERA_HOLIDAY:
            if _bosera_holiday_only(text, body, title, shares, published_on):
                return result('IRRELEVANT', 'FOREIGN_HOLIDAY_CALENDAR_ONLY')
            return result('PENDING', 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED')
        main_code = re.findall(rf'基金主代码:?(?P<code>{_CODE})(?![0-9])', body)
        source_days = re.findall(rf'公告送出日期:?({_DAY})', body)
        if expanded and not updated and _institution_only(body, title, parent, published_on, main_code, source_days,
                                                          resolved_scope=resolved_scope):
            return result('IRRELEVANT', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE')
        verified = main_code == [parent] and len(source_days) == 1 and _day(source_days[0]) == published_on
        heading_text = title
        if extended and (not verified or len(re.findall(_PUBLICATION_LABEL, body)) != 1):
            heading_text = _verify_alternate_identity(text, body, title, parent, published_on)
            verified = heading_text is not None
        if updated and verified:
            footer = _PUBLICATION_FOOTER.search(unicodedata.normalize('NFKC', text))
            if not _verified_fund_codes(body, parent) or footer and _day(footer['day']) != published_on:
                return result('PENDING', 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED')
            v6_heading = _matching_heading(body, title) if v6 else None
            if parser_version == NOTICE_V7 and v6_heading and _COMBINED_HEADING.search(v6_heading) and '合并计算' in body:
                return result('PARSED', 'EXPLICIT_DAILY_ACCOUNT_COMBINED_CAP',
                              _combined_cap(text, v6_heading, shares, published_on))
            if v6_heading and (outside := _v6_outside_scope(body, v6_heading, shares)):
                return result('IRRELEVANT', outside)
            if v6_heading:
                heading_text = v6_heading
            if _institution_only(body, heading_text, parent, published_on, main_code, source_days,
                                 resolved_scope=True, updated=True):
                return result('IRRELEVANT', 'OUTSIDE_PERSONAL_INVESTOR_SCOPE')
            if _untracked_share_only(body, heading_text, shares):
                return result('IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE')
            reminder = _REMINDER_HEADING.search(title)
            if reminder and not v6_heading:
                if _SCOPE_WORDS.search(body) or _PARTIAL_QUALIFIER.search(body):
                    return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')
                if _operations(title[:reminder.start()]):
                    return result('PENDING', 'UNSUPPORTED_OR_AMBIGUOUS_NOTICE')
                events = _updated_continuing_suspension(body, heading_text, reminder, parent, shares, published_on)
                return result('PARSED', 'EXPLICIT_CONTINUING_SUSPENSION', events)
        if (resolved_scope and not updated and verified and '暂停' in title and title.endswith('业务的提示性公告')
                and _CONTINUING_HISTORY.search(body)):
            if _SCOPE_WORDS.search(body):
                return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')
            events = _continuing_suspension(body, title, parent, shares, published_on, resolved_scope=True)
            return result('PARSED', 'EXPLICIT_CONTINUING_SUSPENSION', events)
        if not verified:
            has_publication_label = extended and re.search(_PUBLICATION_LABEL, body)
            if (not updated and not main_code and not source_days and not has_publication_label
                    and '暂停' in title and title.endswith('业务的提示性公告')):
                if resolved_scope and _SCOPE_WORDS.search(body):
                    return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')
                events = _continuing_suspension(body, title, parent, shares, published_on, resolved_scope=resolved_scope)
                return result('PARSED', 'EXPLICIT_CONTINUING_SUSPENSION', events)
            return result('PENDING', 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED')

        if expanded and not updated and _T_SHARE_CHANGE.search(title) and 'T' not in shares.values():
            if re.search(r'[ACDEFIY]类', title):
                return result('PENDING', 'UNRESOLVED_SHARE_SCOPE')
            operative = body.removeprefix(title)
            clause = _one(_T_DATED_RULE, operative)
            _validate_dated_changes(operative, clause)
            if not _UNSCOPED_RULE.search(operative[:clause.start()] + operative[clause.end():]):
                return result('IRRELEVANT', 'OUTSIDE_CNY_QUERY_SCOPE')
            return result('PENDING', 'UNRESOLVED_SHARE_SCOPE')

        if expanded and not resolved_scope and re.search(_AUDIENCE, title):
            return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')
        if extended and _SHORT_SHARE_SCOPE.search(title):
            return result('PENDING', 'UNRESOLVED_SHARE_SCOPE')
        if not expanded and re.search(r'机构(?:投资者|客户)', title):
            institution_heading = _INSTITUTIONAL_HEADING.search(title)
            institution_only = _one(_INSTITUTIONAL_CLAUSE, body)
            personal = _PERSONAL_MENTION.findall(body.removeprefix(title))
            _validate_dated_changes(body, institution_only)
            if (institution_heading and institution_heading[1] == institution_only[1]
                    and _operations(institution_heading[2]) == _operations(institution_only[2])
                    and all(clause.endswith('不受影响') for clause in personal)):
                return result('IRRELEVANT', 'INSTITUTION_ONLY')
            return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')

        dividend = _DIVIDEND_HEADING.search(title) if extended else None
        if dividend:
            if _operations(title[:dividend.start()]) or re.search(r'[A-Z]类(?:基金)?份额', title):
                return result('PENDING', 'UNRESOLVED_SHARE_SCOPE')
            matching = _matching_heading(body, title)
            if not matching:
                return result('PENDING', 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED')
            if resolved_scope and _SCOPE_WORDS.search(body[len(matching):]):
                return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')
            events = _dividend_suspension(body[len(matching):], dividend, parent, shares)
            return result('PARSED', 'EXPLICIT_DIVIDEND_SUSPENSION', events)

        personal_resume = False
        if resolved_scope:
            if updated:
                personal_resume = any(match['verb'] == '恢复' and _scope_values(match)[0] == 'PERSONAL'
                                      and re.search(r'恢复(?:接受|办理)', match[0])
                                      for match in _SCOPED_RULE.finditer(body.removeprefix(heading_text)))
            body, heading_text, customer, channel = _resolve_scope(body, heading_text)
            title = heading_text
        if v6 and v6_heading and (reminder := _REMINDER_HEADING.search(title)):
            if _PARTIAL_QUALIFIER.search(body) or _operations(title[:reminder.start()]):
                return result('PENDING', 'UNSUPPORTED_OR_AMBIGUOUS_NOTICE')
            events = _updated_continuing_suspension(body, title, reminder, parent, shares, published_on, v6=True)
            return result('PARSED', 'EXPLICIT_CONTINUING_SUSPENSION',
                          [dict(event, customer=customer, channel=channel) for event in events])
        if v6 and v6_heading and (rmb_resume := _V6_RMB_HEADING.search(title)):
            events = _v6_rmb_resumption(body, title, rmb_resume, shares)
            return result('PARSED', 'EXPLICIT_OPERATION_RULE',
                          [dict(event, customer=customer, channel=channel) for event in events])
        adjustment = (_ADJUST_HEADING.search(title) if updated else None)
        if v6 and v6_heading and (short_adjustment := _V6_ADJUST_HEADING.search(title)):
            adjustment = short_adjustment
        if adjustment:
            events = _adjust_cap(body, title, adjustment, shares, v6=v6 and bool(v6_heading))
            return result('PARSED', 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP',
                          [dict(event, customer=customer, channel=channel) for event in events])

        verb = '暂停及恢复|暂停|恢复' if expanded else '暂停|恢复'
        ending = r'(?:业务)?(?:的)?公告' if expanded else '业务的公告'
        heading = re.search(rf'(?P<verb>{verb})大额(?P<ops>{_OPS}){ending}$', title)
        if heading:
            if expanded and (_operations(title[:heading.start()]) or re.search(r'[A-Z]类(?:基金)?份额', title)):
                return result('PENDING', 'UNRESOLVED_SHARE_SCOPE')
            events = _large_cap(body, heading, shares, published_on, expanded=expanded, extended=extended, updated=updated)
            if resolved_scope:
                events = [dict(event, customer=customer, channel=channel) for event in events]
            return result('PARSED', 'EXPLICIT_DAILY_ACCOUNT_SHARE_CAP', events)
        events = _simple_rule(body, heading_text, parent, shares, expanded=expanded, extended=extended,
                              updated=updated, personal_resume=personal_resume)
        if resolved_scope:
            events = [dict(event, customer=customer, channel=channel) for event in events]
        return result('PARSED', 'EXPLICIT_OPERATION_RULE', events)
    except _UnresolvedScope:
        return result('PENDING', 'UNRESOLVED_CUSTOMER_SCOPE')
    except (ValueError, ArithmeticError):
        return result('PENDING', 'UNSUPPORTED_OR_AMBIGUOUS_NOTICE')
