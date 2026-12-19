from typing import NamedTuple


class HolidayCalendar(NamedTuple):
    year: int
    days: tuple[tuple[int, int], ...]


# Exact normalized titles select reviewed calendars even when the publication year is wrong.
BOSERA = {
    2026: ((1, 19), (4, 3), (5, 25), (7, 3), (9, 7), (11, 26), (12, 25)),
}
CALENDARS = {
    (parent, f'{name}{year}年境外主要市场节假日暂停申购、赎回等交易类业务公告'):
        HolidayCalendar(year, days)
    for year, days in BOSERA.items()
    for parent, name in (('050025', '博时标普500ETF联接'), ('016055', '博时纳斯达克100ETF联接发起式(QDII)'))
}
