"""Round 2.5. Run with python docs/research/backtests/engine/round2_5.py."""
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from datetime import datetime
from itertools import product
from statistics import median

from interval_runner import ROOT, N, FIELDS, digest, quantiles, triple
from round2 import BOUNDS, WINDOWS, LIMITS, samples, series, barbell
from simulator import Scenario, simulate, MIN_ORDER, BUY_FEE, CONFIRM

REGIMES = {k:v for k,v in WINDOWS.items() if not k.startswith('S2')}
STOPS = {'W1': [(2008,m) for m in range(7,13)], 'R3': [(2022,m) for m in range(1,7)]}
Q0, Q1, Q2 = 'idle_zero_cash', 'queue_mmf_shortbond', 'queue_overflow_dividend'


def group(key):
    regime, limit = key
    name = regime.split('_')[0]
    data = series(regime)
    pairs = []
    stress = limit == 1000 and name in STOPS
    if stress:
        stop = tuple(STOPS[name])
        shock = next(d for d,*_ in data if (d.year,d.month) == stop[2])
    comparisons = {'A-Pure': ('A','Pure')}
    if limit == 100 and name in ('W3','R2'):
        comparisons.update({'Q1-Q0': ('A','Q0'), 'Q2-Q0': ('Q2','Q0')})
    if limit == 1000 and name in ('R2','R3'):
        comparisons['T1-T0'] = ('T1','A')
    for n,p,savings,anchor in samples():
        rows = barbell(data,anchor,0.)
        a = replace(p,tp=None,backflow=0.)
        base = Scenario(savings=savings,daily_limit=limit,queue=Q1)

        def run(policy=a, **changes):
            return simulate(rows,policy,replace(base,**changes),diagnostics=True)

        pair = dict(sample_id=n,A=run(),Pure=run(replace(a,tact_split=0.)))
        if 'Q1-Q0' in comparisons:
            pair.update(Q0=run(queue=Q0),Q2=run(queue=Q2))
        if 'T1-T0' in comparisons:
            pair['T1'] = run(lag=1)
        if stress:
            for months in (6,8):
                scenario = replace(base,income_stop=stop,reserve_months=months)
                r = simulate(rows,a,scenario,expenses={shock:10000})
                if len(r['draws']) != 6 or sum(d['due'] for d in r['draws']) != 40000:
                    raise ValueError('Incomplete shock window')
                pair[f'B{months}'] = r
        pair['delta'] = {k:pair[x]['final_cny']-pair[y]['final_cny']
                         for k,(x,y) in comparisons.items()}
        pairs.append(pair)

    summary = {k:quantiles([p['delta'][k] for p in pairs]) for k in comparisons}
    times = [p['A']['depletion_days'] for p in pairs if p['A']['depletion_days'] is not None]
    summary.update(hits=len(times), depletion_days=median(times+[len(data)]*(N-len(times)))
                   if len(times)>N//2 else None,
                   avg_idle_ratio=median(p['A']['avg_idle_ratio'] for p in pairs))
    for side in ('A','Pure','Q0','Q2','T1','B6','B8'):
        if side not in pairs[0]:
            continue
        runs = [p[side] for p in pairs]
        summary[side] = dict(final_cny=quantiles([r['final_cny'] for r in runs]))
        if side.startswith('B'):
            dates = sorted(r['recovered'] for r in runs)
            summary[side].update(recovered=[dates[0], dates[-1]], shock=str(shock),
                                 **{k:quantiles([r[k] for r in runs]) for k in
                                    ('unpaid_cny','survival_breach_days','max_cash_shortfall')})
    return dict(regime=regime,limit=limit,start=str(data[0][0]),end=str(data[-1][0]),
                days=len(data),summary=summary,pairs=pairs)


def main():
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')+'-round2_5-balanced-diagnostics'
    files = ['engine/'+k+'.py' for k in ('round2_5','round2','simulator','interval_runner')]
    files += ['data/market_data.json','data/long_horizon_data.json']
    hashes = {k:digest(ROOT/k) for k in files}
    config = dict(preset='Balanced', samples=N, windows=REGIMES, limits=LIMITS,
                  base=asdict(Scenario(daily_limit=1000,queue=Q1,savings=2500)),
                  monthly_savings_bounds=[2000,3000], roll=0, anchor_bounds=[.4,.6],
                  riding_weights=[.5,.5], bounds_percent_or_days=dict(zip(FIELDS,BOUNDS)),
                  modes=dict(A='Q1 T0',Pure='A tact_split=0',T1='A lag=1',Q0=Q0,Q1=Q1,Q2=Q2),
                  queue_annual=.02, year_days=365.2425, priority='strategic',
                  stress=dict(months=STOPS,reserve_months=[6,8],cash=10000,limit=1000,
                              emergency_month=3,emergency_cny=10000,net_savings=-5000),
                  friction=dict(min_order=MIN_ORDER,buy_fee=BUY_FEE,confirmation=CONFIRM),
                  policies=[dict(sample_id=n,savings=s,anchor=w,
                                 policy=asdict(replace(p,tp=None,backflow=0.)))
                            for n,p,s,w in samples()],sha256=hashes)
    with ProcessPoolExecutor(max_workers=4) as pool:
        groups = list(pool.map(group,product(REGIMES,LIMITS.values())))
    if hashes != {k:digest(ROOT/k) for k in files}:
        raise RuntimeError('Inputs changed')
    content = report(groups)
    folder = ROOT/'runs'/stamp
    folder.mkdir(exist_ok=False)
    for key,obj in [('config',config),('metrics',dict(groups=groups))]:
        (folder/f'{key}.json').write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n',encoding='utf8')
    (folder/'report.md').write_text(content,encoding='utf8')
    positive = sum(g['summary']['A-Pure']['P50']>0 for g in groups)
    with (ROOT/'INDEX.md').open('a',encoding='utf8') as out:
        out.write(f'|Round 2.5 平衡档诊断（A−纯战略）|[{stamp}](runs/{stamp}/report.md)|5 × 2 × {N}，另含队列、冲击、延迟对照|{positive}/10|\n')
    print(folder)


def report(groups):
    rows = [(g['regime'].split('_')[0],g['limit'],g['summary']) for g in groups]
    lines = ['# Round 2.5 · 平衡档诊断', '',
             '每组 36 个相同分层索引配对。金额为人民币元，期末差额先逐对相减再取 P10 / P50 / P90。单值为中位数，日期为最早至最晚。', '',
             '## 每日限额 100 元下的战略排队', '',
             '|窗口|Q0 期末|Q1 期末|Q2 期末|Q1−Q0|Q2−Q0|',
             '|---|---:|---:|---:|---:|---:|']
    for name,limit,s in rows:
        if 'Q1-Q0' in s:
            values = ' | '.join(f"{s[k]['final_cny']['P50']:,.0f}" for k in ('Q0','A','Q2'))
            lines.append(f"|{name}|{values}|{triple(s['Q1-Q0'])}|{triple(s['Q2-Q0'])}|")
    lines += ['', 'Q0 零息，Q1 隔夜排队余额按假设年化 2% 逐自然日复利并留在原队列，Q2 未成交海外战略款转投境内红利。Q2 改变地域敞口，差额含资产表现差异。', '',
              '## 持有型战术 A 与纯战略', '',
              '|窗口|日限额|A 期末|纯战略期末|A−纯战略|首次低于 10% 的交易日数|触发数 / 36|平均闲置率|',
              '|---|---:|---:|---:|---:|---:|---:|---:|']
    for name,limit,s in rows:
        days = s['depletion_days']
        days = '未达到' if days is None else f'{days:g}'
        lines.append(f"|{name}|{limit}|{s['A']['final_cny']['P50']:,.0f}|{s['Pure']['final_cny']['P50']:,.0f}|"
                     f"{triple(s['A-Pure'])}|{days}|{s['hits']}/36|{s['avg_idle_ratio']:.2%}|")
    lines += ['', '两侧均用 Q1。纯战略保留生存层，战术分流为零。以期初分流额为基准，首日记 0，未触发按晚于窗口末日排序，过半触发才报告中位数。每日收盘战术现金除以战术总市值（含现金），路径内取均值再跨路径取中位数。', '',
              '## S2 失业与第三个月紧急支出', '',
              '|窗口|储备月数|冲击日|未付|低于储备目标交易日 P10 / P50 / P90|现金最大缺口|补足日期范围|',
              '|---|---:|---|---:|---:|---:|---|']
    for name,limit,s in rows:
        if 'B6' in s:
            for key in ('B6','B8'):
                b = s[key]
                lines.append(f"|{name}|{key[1]}|{b['shock']}|{b['unpaid_cny']['P50']:,.0f}|"
                             f"{triple(b['survival_breach_days'],digits=1)}|{b['max_cash_shortfall']['P50']:,.0f}|"
                             f"{' 至 '.join(b['recovered'])}|")
    lines += ['', 'W1 为 2008 年 7–12 月，R3 为 2022 年 1–6 月。每月首个共同交易日支出 5,000，第三月另付 10,000。先用 10,000 现金，再按面值动用 20,000 或 30,000 短债。未付单列，不借款、不卖投资仓、不结转欠款。恢复储蓄后先补现金再补短债。现金缺口仅对照 10,000 元现金目标。', '',
              '## 收盘执行时点', '',
              '|窗口|当日收盘期末|次日收盘期末|次日−当日|',
              '|---|---:|---:|---:|']
    for name,limit,s in rows:
        if 'T1-T0' in s:
            lines.append(f"|{name}|{s['A']['final_cny']['P50']:,.0f}|{s['T1']['final_cny']['P50']:,.0f}|{triple(s['T1-T0'])}|")
    lines += ['', 'S2 与延迟对照均用 A、Q1、日限额 1,000。T+1 在信号收盘确定战略分配和战术买单金额，下一共同交易日按收盘价执行，战略优先，成交后起算冷却与确认。末日新单留作现金。差额衡量同价成交假设的敏感性，不能排除行情复权或跨时区等其他偏差。', '',
              '## 样本与复现', '']
    for g in groups[::2]:
        lines.append(f"- {g['regime']}　{g['start']} 至 {g['end']}，{g['days']} 个共同交易日")
    lines += ['', '沿用 Round 2 平衡档，期初 50 万，月支出 5,000，次月起净储蓄 2,000–3,000。股债金分别为 45%–55%、35%–45%、5%–15%。杠铃短端 40%–60%，其余中长各半，无骑乘加成。W 用上证指数代理红利、现金与人民币折算 IEF 合成债券，R 用境内 ETF 和此前最近的人民币折算 IEF。窗口重叠，未另核验复权。', '',
              '运行 `python docs/research/backtests/engine/round2_5.py`。config.json 的 policies 逐样本覆盖 base 储蓄，组内 limit 覆盖日限额。metrics.json 中 A 兼作 Q1 和当日收盘基准，逐路径保留补足日期与支付明细。']
    return '\n'.join(lines)+'\n'


if __name__ == '__main__':
    main()
