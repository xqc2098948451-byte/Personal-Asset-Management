"""Validation shared by the V6.2 table layouts."""
import re
from datetime import date, timedelta

from .common import _day, _one
from .patterns import _DAY

PD = ('PURCHASE', 'DCA')
ALL = (*PD, 'TRANSFER_IN')


def check(condition):
    if not condition:
        raise ValueError('Missing or inconsistent PDF evidence')


def same_day(text, expected=None, count=None):
    days = [_day(d) for d in re.findall(_DAY, text)]
    check(days and len(set(days)) == 1 and (not expected or days[0] == expected)
          and (not count or len(days) == count))
    return days[0]


def until(day, resume):
    check(resume > day)
    return (date.fromisoformat(resume) - timedelta(days=1)).isoformat()


def share_row(body, shares, action, kinds='AC', answers='是是'):
    # Some PDFs put the values between the two halves of a wrapped column label.
    row = _one(r'(?:交易代码(?P<after>\d{6,240})|(?P<before>\d{6,240})(?:别的)?交易代码)'
               r'该(?:下属)?(?:分级|分类)?基金(?:份额(?:类别)?)?是否(?P<approval>[^。;:]{1,68})', body)
    numbers = row['after'] or row['before']
    codes = re.findall(r'\d{6}', numbers)
    check(len(numbers) == len(kinds) * 6 and len(set(codes)) == len(kinds))
    columns = re.split('下属|各基金份额类别', body[:row.start()])
    check(len(columns) >= 2 and body.count('交易代码') == 1)
    prefix = columns[-2]
    # Exclude ETF, LOF, QDII and the A in A500 from the class suffixes.
    labels = re.findall(r'[ACEITY]', re.sub('ETF|QDII|A500', '', prefix))
    check(''.join(labels) == kinds)
    for code, kind in zip(codes, kinds):
        check(shares.get(code) == kind or (kind not in shares.values() and code not in shares))
    check(set(shares).issubset(codes) and len(set(shares.values())) == len(shares))
    approval = re.split(r'下属|注|2[.、]?其他|2[.、]?(?:日常|申购)|该基金份额类别限制|本基金', row['approval'])[0]
    flags = _one(r'[是否-]+', approval)
    check(len(flags[0]) == len(kinds) and re.fullmatch(answers, flags[0]))
    label = approval.replace(flags[0], '', 1)
    check(label.startswith(action))
    check(not re.search('不开放|不暂停|暂不|除外|仅限', label))
    check('申购' in label or '上述业务' in label or label == '开放')
    return [code for code, flag in zip(codes, flags[0]) if flag == '是' and code in shares]
