"""Balanced paired trials. All inputs are local snapshot series."""
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from datetime import date, datetime
from functools import lru_cache
from itertools import product
from math import isfinite

from interval_runner import (ROOT, N, FIELDS, PRESETS, digest, design,
                             market, quantiles, triple)
from simulator import Scenario, simulate, BUY_FEE, SELL_FEE, MIN_ORDER, CONFIRM, SETTLE

WINDOWS = {
    'W1_2002_2017': ('2002-07-30', '2017-07-29'),
    'W2_2006_2021': ('2006-07-01', '2021-06-30'),
    'W3_2011_2026': ('2011-12-11', '2026-12-10'),
    'R2_2014_2026_Bull_ETF': ('2014-01-01', '2026-12-31'),
    'R3_2020_2026_RateShock': ('2020-01-01', '2026-12-31'),
    'S2_IncomeStop_6M': ('2020-01-01', '2026-12-31'),
}
STOP = tuple((2022, m) for m in range(1, 7))
LIMITS = {'Normal': 1000, 'Strict': 100}
ROLL = (0., .004)
BOUNDS = PRESETS['Balanced']


def samples(bounds=BOUNDS):
    for n, p, savings, anchor in design(bounds):
        yield n, replace(p, equity_weights=(.45, .20, .35)), savings, anchor


@lru_cache
def sources():
    long = market('R4 Full24Y')
    local = market('R2 Bull ETF')
    data = json.loads((ROOT/'data/market_data.json').read_text(encoding='utf-8-sig'))
    cash = dict(data['cash_etf']['rows'])
    # Use the last prior common US/CNY observation at the domestic close.
    j = 0
    domestic = []
    for day, prices in local:
        while j+1 < len(long) and long[j+1][0] < day:
            j += 1
        if long[j][0] >= day:
            raise ValueError(day)
        domestic.append((day, prices, cash[day.isoformat()], long[j][1][3]))
    return long, domestic


@lru_cache
def series(regime, window=None):
    start, end = map(date.fromisoformat, window or WINDOWS[regime])
    long, domestic = sources()
    if regime.startswith('W'):
        # 50% IEF + 50% par cash, rebalanced on common trading dates.
        rows = []
        medium = 1.
        for day, prices in long:
            if start <= day <= end:
                if rows:
                    medium *= .5 + .5*prices[3]/rows[-1][-1]
                rows.append((day, prices, 1., medium, prices[3]))
        return rows
    return [(d, p, cash, p[3], ief) for d,p,cash,ief in domestic if start <= d <= end]


def barbell(rows, anchor, spread):
    """Daily constant mix index. Annual extra return applies only to riding assets."""
    if not .4 <= anchor <= .6:
        raise ValueError(anchor)
    level = 1.
    result = []
    for i, (day, prices, short, medium, long) in enumerate(rows):
        if i:
            prev, _, s, m, l = rows[i-1]
            riding = (medium/m + long/l)/2
            riding *= (1+spread)**((day-prev).days/365.2425)
            level *= anchor*(short/s) + (1-anchor)*riding
        if not isfinite(level) or level <= 0:
            raise ValueError(day)
        result.append((day, [*prices[:3], level, prices[4]]))
    return result


def run_group(key):
    regime, limit, spread = key
    data = series(regime)
    pairs = []
    for n, p, savings, anchor in samples():
        rows = barbell(data, anchor, spread)
        scenario = Scenario(initial=500000, monthly_expense=5000, savings=savings,
                            daily_limit=LIMITS[limit],
                            income_stop=STOP if regime.startswith('S2') else ())
        a = simulate(rows, replace(p, tp=None, backflow=0.), scenario)
        b = simulate(rows, p, scenario)
        if a['sales'] or a['backflow_cny']:
            raise AssertionError('Hold mode sold')
        if scenario.income_stop:
            for r in (a, b):
                if len(r['draws']) != 6 or r['unpaid_cny'] or not r['recovered']:
                    raise AssertionError(r)
        delta = {k:b[k]-v for k,v in a.items() if isinstance(v, (int, float))}
        pairs.append(dict(sample_id=n, A=a, B=b, delta=delta))
    summary = {side:{k:quantiles([r[side][k] for r in pairs]) for k in pairs[0]['delta']}
               for side in ('A','B','delta')}
    return dict(regime=regime, preset='Balanced', limit=limit, roll=spread,
                start=str(data[0][0]), end=str(data[-1][0]), days=len(data),
                summary=summary, pairs=pairs)


def main():
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')+'-round2-balanced-barbell'
    files = ['engine/'+k+'.py' for k in ('round2','simulator','interval_runner')]
    files += ['data/market_data.json','data/long_horizon_data.json']
    hashes = {k:digest(ROOT/k) for k in files}
    config = dict(preset='Balanced', initial=500000, monthly_expense=5000,
                  reserve=dict(cash=10000, short_par_90d=20000), goal=3000000, rearm=.95,
                  windows=WINDOWS, income_stop_S2=STOP, limits=LIMITS, priority='strategic',
                  roll=ROLL, riding_weights=[.5,.5], anchor_bounds=[.4,.6],
                  monthly_savings_bounds=[2000,3000], samples=N, sha256=hashes,
                  modes=dict(A=dict(tp=None,backflow=0), B='sampled policy'), delta='B-A',
                  bounds_percent_or_days=dict(zip(FIELDS,BOUNDS)),
                  policies=[dict(sample_id=n, savings=s, anchor=w, policy=asdict(p))
                            for n,p,s,w in samples()],
                  friction=dict(min_order=MIN_ORDER,buy_fee=BUY_FEE,sell_fee=SELL_FEE,
                                days=30,confirmation=CONFIRM,settlement=SETTLE))
    with ProcessPoolExecutor(max_workers=4) as pool:
        groups = list(pool.map(run_group, product(WINDOWS, LIMITS, ROLL)))
    if hashes != {k:digest(ROOT/k) for k in files}:
        raise RuntimeError('Inputs changed')
    folder = ROOT/'runs'/stamp
    folder.mkdir(exist_ok=False)
    for key, data in [('config',config),('metrics',dict(groups=groups))]:
        (folder/f'{key}.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n',encoding='utf8')
    (folder/'report.md').write_text(report(groups),encoding='utf8')
    positive = sum(g['summary']['delta']['final_cny']['P50']>0 for g in groups)
    with (ROOT/'INDEX.md').open('a',encoding='utf8') as out:
        out.write(f'|Round 2 平衡杠铃（B−A）|[{stamp}](runs/{stamp}/report.md)|6 × 2 × 2 × {N}|{positive}/{len(groups)}|\n')
    print(folder)


def report(groups):
    lines = ['# Round 2 · 平衡档杠铃与战术退出', '',
             'A 持有战术仓，B 止盈后回流。每组 36 对，共 864 对。金额单位为元。除差额列外均为中位数。差额先按同一样本计算 B−A，再线性插值。', '',
             '|窗口|日限额|骑乘加成|A 期末|B 期末|差额 P10 / P50 / P90|B 胜出对数|年化 TWR % A / B|最大回撤 % A / B|B 止盈次数|B 已回流|',
             '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for g in groups:
        s = g['summary']
        def both(key):
            return ' / '.join(f"{s[side][key]['P50']*100:.2f}" for side in 'AB')
        wins = sum(p['delta']['final_cny']>0 for p in g['pairs'])
        lines.append('|'+ '|'.join([
            g['regime'].split('_')[0], str(LIMITS[g['limit']]), f"{g['roll']:.1%}",
            *(f"{s[k]['final_cny']['P50']:,.0f}" for k in 'AB'),
            triple(s['delta']['final_cny']), str(wins), both('annual_twr'), both('max_drawdown'),
            f"{s['B']['sales']['P50']:g}", f"{s['B']['backflow_cny']['P50']:,.0f}"])+'|')
    stressed = [p[k] for g in groups if g['regime'].startswith('S2')
                for p in g['pairs'] for k in 'AB']
    dates = [r['recovered'] for r in stressed]
    lines += ['', '## S2 生存层', '',
              f"共 {len(stressed)} 条路径。2022 年 1 至 6 月每月首个交易日取消储蓄，支出 5,000。前两个月用现金，后四个月按面值取短债。"
              f"六月支付后余额最低 {min(r['draws'][-1]['remaining'] for r in stressed):,.0f} 元，未覆盖支出最大 {max(r['unpaid_cny'] for r in stressed):,.0f} 元。"
              '第六个月刚好用尽，额外支出没有缓冲。投资账户继续按规则交易，未向生活费转账。', '',
              f"7 月恢复原储蓄，先补现金再补短债，补足 30,000 元的日期为 {min(dates)} 至 {max(dates)}。"
              'survival_breach_days 统计低于目标的交易日，max_cash_shortfall 统计现金距目标的差额，unpaid_cny 才是无法支付的支出。', '',
              '## 数据覆盖', '']
    for g in groups[::4]:
        lines.append(f"- {g['regime']}　{g['start']} 至 {g['end']}，{g['days']} 个共同交易日")
    lines += ['', '## 模型与限制', '',
              '- W1 从 IEF 可用日起算，W2 取年中到年中，W3 从样本末日倒推，均按 15 年截取。R2 覆盖 13 个自然年份，首尾不足整年。S2 与 R3 共用行情。',
              '- W 使用 SPY、QQQ、上证指数（红利替代）、GC=F 及 IEF，美元资产沿用当日或之前最近汇率。短端为零息人民币现金，中端为每日等权 IEF 人民币收益与现金的低久期代理，长端为 IEF。缺少独立的中短债历史序列。',
              '- R/S 使用人民币标普、纳指、红利和黄金 ETF，短中端为 511880、511010，长端用此前最近共同交易日的人民币折算 IEF，含美元风险。所有窗口直接使用输入价格，未另补分红或核验复权，未统一跨时区收盘。',
              '- 债券桶按日恒权，短端抽取 40%–60%，其余中长各半。基准无额外收益，敏感性仅对中长端按自然日复利加 0.4%/年。桶内未计再平衡成本，未模拟单券到期交易。生存层另计，90 天短债假设可随时按面值兑付。',
              '- 期初 50 万元，先留 1 万现金和 2 万短债。次月起每月净储蓄按样本固定（2,000–3,000，三档储蓄与三档短端等频交叉）。股债在可行区间抽样后黄金补足。先补下限再补目标，新增权益按 45/20/35 分配，战略股金不卖。达 300 万暂停战术分流，回落至 95% 恢复。',
              '- 战术按含当日滚动高点、回撤深度和自然日冷却买入，受现金及单仓约束，A 不卖也不借款。B 按确认仓总成本止盈，净利润按样本比例回流。两海外权益共用额度，战略先行，标普先于纳指，未成交战略款保留原用途。',
              '- 最低 100 元，申购费 0.12%，海外/境内 T+2/1 确认，不足 30 自然日卖出收 0.5%，T+5/3 到账后回流。收盘信号同价成交，无滑点。净值含在途款，回撤剔除外部现金流。窗口重叠，分位仅反映样本敏感性。',
              '- 仓库根目录运行 `python docs/research/backtests/engine/round2.py`。config.json 保存参数及输入哈希，metrics.json 按 sample_id 关联样本，含逐路径结果与分位。']
    return '\n'.join(lines)+'\n'


if __name__ == '__main__':
    main()
