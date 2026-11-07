"""Small explicit product fields; never infer a manager or sales qualification."""
from .eid_transport import _HTML


def manager_name(body):
    values=set()
    for row in _HTML(body).root.walk():
        if row.tag!='tr':continue
        cells=[child.text().strip() for child in row.children
               if not isinstance(child,str) and child.tag in ('td','th')]
        if len(cells)==2 and cells[0] in ('基金管理人','基金管理人名称'):
            value=cells[1]
            if not value or len(value)>256 or value in ('—','-','未提供','暂无'):
                return None
            values.add(value)
    return next(iter(values)) if len(values)==1 else None
