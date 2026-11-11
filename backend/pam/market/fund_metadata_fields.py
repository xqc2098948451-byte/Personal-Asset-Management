"""Small explicit product fields; never infer a manager or sales qualification."""
from .eid_transport import _HTML

MANAGER_PARSER_VERSION = 'EID_MANAGER_PAIRS_V2'

def manager_name(body, *, legacy=False):
    values = set()
    widths = (2,) if legacy else (2, 4)
    for row in _HTML(body).root.walk():
        if row.tag != 'tr':
            continue
        cells = [child.text().strip() for child in row.children
                 if not isinstance(child, str) and child.tag in ('td', 'th')]
        if len(cells) not in widths:
            continue
        for label, value in zip(cells[::2], cells[1::2]):
            if label not in ('基金管理人', '基金管理人名称'):
                continue
            if not value or len(value) > 256 or value in ('—', '-', '未提供', '暂无'):
                return None
            values.add(value)
    return next(iter(values)) if len(values) == 1 else None
