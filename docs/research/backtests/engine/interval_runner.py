"""Run from any directory with Python 3.10+."""
import hashlib
import json
import math
from dataclasses import asdict, replace
from datetime import date, datetime
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from simulator import Policy, Scenario, simulate

ROOT = Path(__file__).resolve().parents[1]
N = 36
SCENARIO = Scenario()
FIELDS = "equity bond gold tact_split alpha cooldown_days dd_trigger tp backflow single_asset_cap tact_cash_floor lookback_trading_days".split()
PRESETS = {
    "Conservative": [(20,30),(60,70),(5,15),(3,5),(8,12),(10,18),(-18,-12),(18,25),(60,80),(40,60),(0,15),(126,504)],
    "Balanced": [(45,55),(35,45),(5,15),(3,7),(12,18),(5,10),(-16,-12),(22,30),(40,60),(50,70),(0,10),(126,504)],
    "Aggressive": [(65,75),(15,25),(5,15),(5,10),(18,25),(3,7),(-12,-8),(25,35),(20,40),(60,80),(0,10),(126,504)]
}
REGIMES = {
    "R1 Crisis": ("long_horizon_data",2002,2013),
    "R2 Bull ETF": ("market_data",2014,2026),
    "R3 RateShock": ("market_data",2020,2026),
    "R4 Full24Y": ("long_horizon_data",2002,2026),
    "S1 Tail": ("market_data",2020,2026)
}
SHOCK = "2022-01-04"


SEED = 31032


def sample(bounds, count=N):
    return [p for _, p in indexed_sample(bounds, count)]


def design(bounds, count=N):
    """Cross the two scenario factors, then constrain independent policy columns."""
    from random import Random
    from statistics import correlation
    rng = Random(SEED)
    cells = [(s,w) for s in (2000,2500,3000) for w in (.4,.5,.6)]
    grid = (cells*((count+8)//9))[:count]
    rng.shuffle(grid)
    columns = list(zip(*grid))

    def independent(col):
        return count < 27 or all(abs(correlation(col, other)) < .25 for other in columns)

    # Equity, bonds and residual gold sum to one and cannot be mutually independent.
    for _ in range(10000):
        targets = []
        for i in range(count):
            e = bounds[0][0] + (bounds[0][1]-bounds[0][0])*(i+rng.random())/count
            b = rng.uniform(max(bounds[1][0],100-e-bounds[2][1]),
                            min(bounds[1][1],100-e-bounds[2][0]))
            targets.append((e/100,b/100,(100-e-b)/100))
        rng.shuffle(targets)
        if all(independent(c) for c in zip(*targets)):
            break
    else:
        raise ValueError('Infeasible target design')
    columns.extend(zip(*targets))
    for j,(a,b) in enumerate(bounds[3:],3):
        for _ in range(10000):
            strata = [(i+rng.random())/count for i in range(count)]
            rng.shuffle(strata)
            col = [a+int((b-a+1)*u) if j in (5,11) else (a+(b-a)*u)/100 for u in strata]
            if independent(col):
                columns.append(col)
                break
        else:
            raise ValueError('Infeasible policy design')
    lower = tuple(a/100 for a,_ in bounds[:3])
    for i, (s,w) in enumerate(grid):
        yield i+1, Policy(targets[i], lower, *(c[i] for c in columns[5:])), s, w


def indexed_sample(bounds, count=N):
    return [(i,p) for i,p,_,_ in design(bounds,count)]


def market(name):
    source, start, end = REGIMES[name]
    data = json.loads((ROOT/'data'/f'{source}.json').read_text(encoding='utf-8-sig'))
    long = source == 'long_horizon_data'
    keys = ('spy','qqq','sse','ief','gld') if long else ('sp500','nasdaq100','dividend','bond_5y','gold')
    tables = [dict(data[k]['rows']) for k in keys]
    fx = iter(sorted(data['usdcny']['rows'])) if long else iter(())
    quote = next(fx, None)
    rate = None if long else 1.
    rows = []
    for day in sorted(set.intersection(*(set(t) for t in tables))):
        if not start <= int(day[:4]) <= end:
            continue
        while quote and quote[0] <= day:
            rate = quote[1]
            quote = next(fx, None)
        if rate is None:
            continue
        prices = [t[day]*(rate if j != 2 else 1.) for j,t in enumerate(tables)]
        if name.startswith('S1') and day >= SHOCK:
            prices = [x*m for x,m in zip(prices,(.45,.45,.45,.85,1.))]
        if not all(math.isfinite(x) and x > 0 for x in prices):
            raise ValueError(day)
        rows.append((date.fromisoformat(day), prices))
    return rows


def quantiles(values):
    v = sorted(values)
    def q(f):
        k = (len(v)-1)*f
        return v[int(k)] + (k-int(k))*(v[math.ceil(k)]-v[int(k)])
    return {k:q(f) for k,f in zip(('P10','P50','P90'),(.1,.5,.9))}


def run_pair_group(key):
    regime, preset = key
    rows = market(regime)
    pairs = []
    for p in sample(PRESETS[preset]):
        a = simulate(rows,p,SCENARIO)
        b = simulate(rows,replace(p,tact_split=0.),SCENARIO)
        pairs.append(dict(strategy=a, pure=b, delta={k:a[k]-b[k] for k in a}))
    summary = {side:{k:quantiles([r[side][k] for r in pairs]) for k in pairs[0][side]}
               for side in pairs[0]}
    return dict(regime=regime,preset=preset,start=str(rows[0][0]),end=str(rows[-1][0]),
                days=len(rows),summary=summary,pairs=pairs)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def triple(q, scale=1, digits=0):
    return ' / '.join(f'{q[k]*scale:,.{digits}f}' for k in ('P10','P50','P90'))


def report(groups):
    lines = ['# Round 1 · 区间与摩擦', '',
             '每档 36 个分层可行样本，跨场景复用。每格依次为 P10 / P50 / P90，按排序位置线性插值。差额先逐对相减。', '',
             '|场景|预设|期末净值（元）|纯战略（元）|配对差额（元）|年化时间加权收益 %|最大回撤 %|',
             '|---|---|---:|---:|---:|---:|---:|']
    for g in groups:
        s = g['summary']
        a = s['strategy']
        cells = [g['regime'],g['preset'],triple(a['final_cny']),triple(s['pure']['final_cny']),
                 triple(s['delta']['final_cny']),triple(a['annual_twr'],100,2),triple(a['max_drawdown'],100,2)]
        lines.append('|'+ '|'.join(cells)+'|')
    lines += ['', '## 数据与生存检查', '']
    for g in groups[::3]:
        lines.append(f"- {g['regime']}　{g['start']} 至 {g['end']}，共同交易日 {g['days']} 天")
    all_runs = [pair[side] for g in groups for pair in g['pairs'] for side in ('strategy','pure')]
    lines += ['', f"全部 {len(all_runs)} 条路径中，最长累计生存层缺口为 {max(r['survival_breach_days'] for r in all_runs)} 天，最大现金缺口为 {max(r['max_cash_shortfall'] for r in all_runs):,.2f} 元。",
              '', 'S1 在 R3 自 '+SHOCK+' 起将权益价格永久乘 0.45、债券乘 0.85。5 年债 ETF 代替长债，仅模拟价格冲击。生存层独立，短债按面值零息滚动，未叠加失业、支出或短债信用冲击，零缺口仅验证隔离。', '',
              '## 口径与复现', '',
              '- 假设期初 50 万元，生活费每月 5000 元，留 2 个月现金和 4 个月 90 天短债。次月起每月首个交易日净储蓄 8000 元。净值达 300 万停止新增战术分流，降至 95% 恢复。',
              '- R1/R4 使用 SPY、QQQ、上证指数、IEF、GC=F，除上证外按当日或此前最近 USD/CNY 换算。R2/R3/S1 使用人民币标普、纳指、红利、5 年债和黄金 ETF。直接使用输入价格，未另补分红或验证复权。各市场按日期对齐，未校正跨时区收盘差。',
              '- 权益分层，债券在可行区间抽样，黄金补足 100%。每个样本以抽得的权重为调仓中心，先补区间下限再按中心缺口比例投入，权益新增等分三份。未成交金额保留原用途。纯战略只将分流比例置零。',
              '- 三只权益从首日累积滚动高点，含当日，回撤深者优先。每次取剩余战术现金的 alpha，买入时约束单仓和现金比例，冷却按资产和自然日。按当日收盘信号及价格成交，未计滑点，可能偏乐观。',
              '- 两只海外权益共享每日 3000 元额度，战略优先。最低 100 元，申购扣 0.12%，海外/境内 T+2/1 确认。按确认仓总成本止盈清仓，确认起不足 30 自然日逐笔收 0.5%，T+5/3 交易日到账才转出净利润指定比例。',
              '- 净值含待确认市值与赎回在途款。回撤基于剔除外部现金流的净值指数。区间分位仅描述参数敏感性，历史窗口重叠。metrics.json 含逐对结果和全部指标分位。', '',
              '在仓库根目录运行 `python docs/research/backtests/engine/interval_runner.py`。输入与源码 SHA-256 见 config.json。']
    return '\n'.join(lines)+'\n'


def main():
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')+'-round1-interval-friction'
    files = [ROOT/'data'/f'{k}.json' for k in ('market_data','long_horizon_data')]
    files += [ROOT/'engine'/f'{k}.py' for k in ('simulator','interval_runner')]
    hashes = {str(f.relative_to(ROOT).as_posix()):digest(f) for f in files}
    config = dict(scenario=asdict(SCENARIO),regimes=REGIMES,shock_start=SHOCK,
                  shock_multipliers=[.45,.45,.45,.85,1], samples=N,sha256=hashes,
                  bounds_percent_or_days={k:dict(zip(FIELDS,v)) for k,v in PRESETS.items()},
                  policies={k:list(map(asdict,sample(v))) for k,v in PRESETS.items()},
                  friction=dict(min_order=100,buy_fee=.0012,sell_fee=.005,days=30,
                                confirmation=[2,2,1,1,1],settlement=[5,5,3]))
    with ProcessPoolExecutor(max_workers=4) as executor:
        groups = list(executor.map(run_pair_group,[(r,p) for r in REGIMES for p in PRESETS]))
    if any(digest(f)!=hashes[f.relative_to(ROOT).as_posix()] for f in files):
        raise RuntimeError('Inputs changed during run')
    folder = ROOT/'runs'/stamp
    folder.mkdir(parents=True,exist_ok=False)
    for key, data in [('config',config),('metrics',dict(groups=groups))]:
        (folder/f'{key}.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n',encoding='utf8')
    (folder/'report.md').write_text(report(groups),encoding='utf8')
    index = ROOT/'INDEX.md'
    positive = sum(g['summary']['delta']['final_cny']['P50']>0 for g in groups)
    with index.open('a',encoding='utf8') as out:
        if not out.tell():
            out.write('# 回测索引\n\n|轮次|快照|配对样本|期末差额中位数为正的组合|\n|---|---|---:|---:|\n')
        out.write(f'|Round 1 区间与摩擦|[{stamp}](runs/{stamp}/report.md)|5 × 3 × {N}|{positive}/{len(groups)}|\n')
    print(folder)


if __name__ == '__main__':
    main()
