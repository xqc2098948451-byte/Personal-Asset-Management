"""E Fund 3-table layout contract grounded in sample PDF headers."""
import re
from unicodedata import normalize

COMPANY_ID = 'efund'
PARSER_ID = 'efund_pdf_v1'
PARSER_VERSION = '1'
TABLE_HEADERS = {
    '当前账户余额合计表': ('基金名称', '基金代码', '当前余额(份)', '销售机构', '净值日期', '单位净值', '参考市值'),
    '对账期内交易流水表': ('基金名称', '确认日期', '业务类型', '成交净值', '确认份额', '确认金额',
                       '手续费', '单位', '销售机构', '确认结果'),
    '对账期内分红流水表': ('基金名称', '分红日期', '分红方式', '红利再投净值', '分红份额', '分红金额', '单位', '销售机构'),
}
TX_TYPE_MAP = {
    '申购': 'PURCHASE', '定期定额申购': 'DCA_PURCHASE', '赎回': 'REDEMPTION',
    '转托管转入': 'CUSTODY_TRANSFER_IN', '转托管转出': 'CUSTODY_TRANSFER_OUT',
    '红利再投': 'DIVIDEND_REINVEST', '现金分红': 'CASH_DIVIDEND',
}
CONFIRM_STATUS_MAP = {
    '确认成功': 'CONFIRMED', '确认失败': 'FAILED', '待确认': 'PENDING', '确认中': 'PENDING',
}
DIVIDEND_MODE_MAP = {'红利再投': 'REINVEST', '现金分红': 'CASH'}


def normalize_fund_name(name: str) -> str:
    """Remove layout breaks, retaining meaningful inline hyphens and class suffixes."""
    text = normalize('NFKC', name).replace('\u00ad', '')
    text = re.sub(r'[-‐][ \t]*[\r\n]+|[\r\n]+[ \t]*[-‐]', '', text)
    return re.sub(r'\s+', '', text)


def money_market_name(name: str) -> bool:
    return '货币' in normalize_fund_name(name)
