import re

from .common import _day, _normalized_heading, _one, _operations
from .patterns import (
    _CAP_ROW, _CLASS_SUFFIX, _CODE, _DAY, _DIVIDEND_OPS, _OPS, _SHARE_CLASS_LABEL, _SHARE_CODE_LABEL,
    _SHARE_QUALIFIER, _TABLE_ROW_END,
)

_SEPARATOR = r'[、,/]'
_CLASS_NAME = r'[\u4e00-\u9fffA-Za-z0-9().-]*?'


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
