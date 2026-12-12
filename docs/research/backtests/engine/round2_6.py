"""Peak-entry stress test. Run with python docs/research/backtests/engine/round2_6.py."""
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from datetime import datetime
from itertools import product

from interval_runner import ROOT, N, FIELDS, digest, quantiles, triple
from round2 import BOUNDS, LIMITS, samples, series, barbell
from simulator import Scenario, simulate, BUY_FEE, CONFIRM, MIN_ORDER

WINDOWS = {
    'Peak1_2007_10_16': ('2007-10-16', '2022-10-14'),
    'Peak2_2015_06_12': ('2015-06-12', '2026-12-11'),
    'Peak3_2021_11_19': ('2021-11-19', '2026-12-11'),
}
ENTRY = {'P0_LumpSum': 1, 'P1_Staged12M_Accel': 12, 'P2_Staged24M_Accel': 24}
METRICS = ('max_drawdown', 'max_underwater_days', 'final_cny')
BASE = Scenario(savings=2500, daily_limit=1000, queue='queue_mmf_shortbond')


def policies():
    for n, p, savings, anchor in samples():
        yield n, replace(p, tp=None, backflow=0.), savings, anchor


def group(key):
    name, limit = key
    long = name.startswith('Peak1')
    data = series('W' if long else 'R', WINDOWS[name])
    if (str(data[0][0]), str(data[-1][0])) != WINDOWS[name]:
        raise ValueError(f'Incomplete window {name}')
    cash = None if long else [row[2] for row in data]
    pairs = []
    for n, policy, savings, anchor in policies():
        rows = barbell(data, anchor, 0.)
        pair = dict(sample_id=n)
        for strategy, months in ENTRY.items():
            scenario = replace(BASE, savings=savings, daily_limit=limit, entry_months=months)
            result = simulate(rows, policy, scenario, diagnostics=True, cash_index=cash)
            if result['sales'] or result['backflow_cny']:
                raise AssertionError('Hold mode sold')
            pair[strategy[:2]] = result
        pair['delta'] = {side+'-P0': {k:pair[side][k]-pair['P0'][k] for k in METRICS}
                         for side in ('P1','P2')}
        pairs.append(pair)
    summary = {}
    for side in ('P0','P1','P2','P1-P0','P2-P0'):
        results = [(p['delta'] if '-' in side else p)[side] for p in pairs]
        summary[side] = {k:quantiles([r[k] for r in results]) for k in METRICS}
    return dict(regime=name, limit=limit, start=WINDOWS[name][0], end=WINDOWS[name][1],
                days=len(data), summary=summary, pairs=pairs)


def report(groups):
    lines = ['# Round 2.6 · 高点入场压力测试', '',
             '每格为 36 个相同分层样本的 P10 / P50 / P90，线性插值。差额先按样本相减。'
             '最大回撤按剔除外部现金流的单位净值计算，损失记正值，差额单位为百分点。'
             '最长水下期从前高至首次恢复计算自然日，期末仍未恢复的区间截至末日。', '',
             '初始 50 万元，月支出 5,000 元，预留 6 个月，月净结余 2,000–3,000 元。'
             '平衡档股 45–55%、债 35–45%、金 5–15%，沿用 Round 2 杠铃、战术仓与 A 模式，仅买入。'
             '战略优先，共享每日 QDII 额度，Q1 排队年化 2%。', '',
             'P0 首日提交全部初始战略订单。P1 / P2 首日提交债金，战略股票自首日起分 12 / 24 期，'
             '后续每月首个交易日释放等额本金及对应收益。各资产从窗口首日开始计算滚动高点，'
             '回撤进入样本阈值（12–16%）时多释放一期，离开后可再触发。新增结余照常分配。', '',
             'Peak1 使用长周期人民币折算序列，待分期资金按年化 2% 计息，杠铃短端按面值，'
             '中端为 IEF 与面值现金各半。Peak2 / Peak3 使用境内 ETF，待分期资金与短端跟踪 cash_etf，'
             '中端为五年债，长端采用前一可用共同交易日人民币 IEF。全部窗口杠铃额外收益为零。'
             '指定起点与区间长度不同，分位数描述参数敏感性，不能视作未来发生概率。', '']
    for g in groups:
        lines += [f"## {g['regime']} · {g['limit']:,} 元/日", '',
                  f"{g['start']} 至 {g['end']}，{g['days']} 个交易日。", '',
                  '|策略|最大回撤（%）|最长水下期（天）|期末净资产（元）|',
                  '|---|---:|---:|---:|']
        for side, r in g['summary'].items():
            lines.append(f"|{side}|{triple(r['max_drawdown'],100,2)}|"
                         f"{triple(r['max_underwater_days'],1,1)}|{triple(r['final_cny'])}|")
        lines.append('')
    return '\n'.join(lines)


def main():
    folder = ROOT/'runs'/datetime.now().strftime('%Y%m%d-%H%M%S-round2_6-peak-entry')
    files = ['engine/'+k+'.py' for k in ('round2_6','round2','simulator','interval_runner')]
    files += ['data/market_data.json','data/long_horizon_data.json']
    hashes = {k:digest(ROOT/k) for k in files}
    config = dict(preset='Balanced', mode='A', samples=N, windows=WINDOWS, limits=LIMITS,
                  base=asdict(BASE), entry_months=ENTRY, acceleration='one per threshold crossing',
                  staged_yield=['2% annual','cash_etf','cash_etf'], queue_annual=.02,
                  year_days=365.2425, priority='strategic', roll=0, anchor_bounds=[.4,.6],
                  riding_weights=[.5,.5], monthly_savings_bounds=[2000,3000],
                  bounds_percent_or_days=dict(zip(FIELDS,BOUNDS)),
                  friction=dict(min_order=MIN_ORDER,buy_fee=BUY_FEE,confirmation=CONFIRM),
                  policies=[dict(sample_id=n,savings=s,anchor=w,policy=asdict(p))
                            for n,p,s,w in policies()], sha256=hashes)
    with ProcessPoolExecutor(max_workers=4) as pool:
        groups = list(pool.map(group, product(WINDOWS,LIMITS.values())))
    if hashes != {k:digest(ROOT/k) for k in files}:
        raise RuntimeError('Inputs changed')
    content = report(groups)
    folder.mkdir(exist_ok=False)
    for key,obj in [('config',config),('metrics',dict(groups=groups))]:
        (folder/f'{key}.json').write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n',encoding='utf8')
    (folder/'report.md').write_text(content,encoding='utf8')
    print(folder)


if __name__ == '__main__':
    main()
