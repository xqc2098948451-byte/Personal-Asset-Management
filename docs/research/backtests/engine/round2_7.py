"""Paired QDII cost and provider sensitivity, using local Round 2 inputs."""
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from datetime import date, datetime
from math import log1p

from interval_runner import ROOT, N, digest, quantiles, triple, FIELDS
from round2 import WINDOWS, BOUNDS, samples, series, barbell
from simulator import Scenario, simulate, YEAR_DAYS, MIN_ORDER, CONFIRM

WINDOW = {k:v for k,v in WINDOWS.items() if k.startswith(('W3_', 'R2_'))}
BASE = Scenario(savings=2500, daily_limit=1000, queue='queue_mmf_shortbond')
FEES = {'A_LowFee': (.0012, .0065), 'C_LowFee': (0., .0095),
        'A_HighFee': (.0012, .011), 'C_HighFee': (0., .014)}
STOP = date(2024, 1, 1)
METRICS = ('final_cny', 'annual_twr')
QUEUE = ('queue_completion_days', 'queue_calendar_days')


def breakeven():
    a, x = FEES['A_LowFee']
    c, y = FEES['C_LowFee']
    days = (log1p(-c)-log1p(-a))/(log1p(-x/YEAR_DAYS)-log1p(-y/YEAR_DAYS))
    return dict(days=days, months=days*12/YEAR_DAYS)


def scenario(limit, tier='A_LowFee', schedule=()):
    buy, annual = FEES[tier]
    return replace(BASE, daily_limit=limit, quota_schedule=schedule,
                   buy_fees=(buy, buy)+BASE.buy_fees[2:], annual_fees=(annual, annual, 0, 0, 0))


def cases():
    for limit in (1000, 300):
        yield f'A_{limit}', {k:scenario(limit,k) for k in FEES}
    providers = {'Ref_1000': scenario(1000)}
    for n in (1,2,3):
        name = '1_Provider' if n == 1 else f'{n}_Providers'
        normal = ((date(2011,1,1), (100,)*n),)
        providers[name] = scenario(100*n, schedule=normal)
        providers[name+'_Suspend'] = scenario(100*n, schedule=normal+((STOP,(0,)+(100,)*(n-1)),))
    yield 'B', providers


def policies():
    for n, p, savings, anchor in samples():
        yield n, replace(p, tp=None, backflow=0.), savings, anchor


def group(args):
    regime, part, configs = args
    data = series(regime)
    keys = METRICS+QUEUE if part == 'B' else METRICS
    ref = 'Ref_1000' if part == 'B' else 'A_LowFee'
    pairs = []
    for n, policy, savings, anchor in policies():
        rows = barbell(data, anchor, 0.)
        results = {}
        for name, config in configs.items():
            r = simulate(rows, policy, replace(config, savings=savings), diagnostics=True)
            if r['sales'] or r['backflow_cny']:
                raise AssertionError('Unexpected sale')
            results[name] = {k:r[k] for k in keys}
        diff = {name+'-'+ref: {k:v-results[ref][k] if v is not None and results[ref][k] is not None
                               else None for k,v in result.items()}
                for name,result in results.items() if name != ref}
        pairs.append(dict(sample_id=n, results=results, delta=diff))
    summary = {}
    for section in ('results','delta'):
        for name in pairs[0][section]:
            stats = {}
            for key in keys:
                values = [p[section][name][key] for p in pairs]
                valid = [v for v in values if v is not None]
                stats[key] = quantiles(valid) if valid else None
                if key == 'queue_completion_days':
                    stats['completed'] = len(valid)
            summary[name] = stats
    return dict(regime=regime, part=part, reference=ref, start=str(data[0][0]),
                end=str(data[-1][0]), days=len(data), summary=summary, pairs=pairs)


def report(groups):
    b = breakeven()
    lines = ['# Round 2.7 · 美股 QDII 费用与渠道数量', '',
             f"**单笔持有费率平衡点为 {b['months']:.9f} 个月（{b['days']:.6f} 自然日）。** "
             '相同成交日和底层收益下，短于该期限 C 低费更优，超过后 A 低费更优。'
             '令 D = 365.2425，解 0.9988 × (1 − 0.0065/D)^t = (1 − 0.0095/D)^t，月数为 12t/D。', '',
             '初始 50 万元，月支出 5,000 元，预留 6 个月，月净结余 2,000–3,000 元。'
             '股 45–55%、债 35–45%、金 5–15%。沿用 Round 2 杠铃，额外收益为零，'
             '模式 A 长持，战略优先，Q1 队列年化 2%。W3 为人民币折算序列，R2 为境内 ETF，覆盖 13 个自然年份。', '',
             '两只美股资产申购费从订单金额扣除，运营费按自然日复利扣减持仓净值，跨休市日累计，'
             '成交当日新购份额不扣运营费。信号使用原行情。其余资产申购费 0.12%。'
             '情景费用叠加于历史价格，未还原 ETF 内含费用。', '',
             '|类别|申购费|年运营费（含销售服务费）|','|---|---:|---:|']
    for name,(buy,annual) in FEES.items():
        lines.append(f'|{name}|{buy:.2%}|{annual:.2%}|')
    lines += ['', 'B 统一用 A_LowFee，每家公司每日 100 元，合并额度供两只美股资产和战略、战术仓共享。'
              'Suspend 自 2024-01-01 至期末停一家，存量继续持有。Ref_1000 固定每日 1,000 元。'
              '清队按各资产首日战略本金先进先出，后续结余及利息不计入初始本金。'
              '首日计第 1 天，成交即扣减，低于起购额的尾款须等合单。未清样本仅排除于清队分位数。', '',
              '各格为 36 个分层样本的 P10 / P50 / P90，线性插值。差额先逐样本减基准，'
              '负值表示低于基准，TWR 差额单位为百分点。分位数反映参数敏感性。', '']
    for g in groups:
        provider = g['part'] == 'B'
        title = 'B · 公司数量与暂停申购' if provider else 'A · 每日额度 '+g['part'][2:]+' 元'
        lines += [f"## {g['regime']} · {title}", '',
                  f"{g['start']} 至 {g['end']}，{g['days']} 个交易日，基准 {g['reference']}。", '',
                  '|配置或配对差额|期末净资产（元）|TWR CAGR（% / 差额为百分点）|'
                  + ('清队交易日|清队自然日|已清样本数|' if provider else ''),
                  '|---|---:|---:|' + ('---:|---:|---:|' if provider else '')]
        for name,r in g['summary'].items():
            row = f"|{name}|{triple(r['final_cny'])}|{triple(r['annual_twr'],100,4)}|"
            if provider:
                for k in QUEUE:
                    row += (triple(r[k],1,1) if r[k] else '—')+'|'
                row += f"{r['completed']}|"
            lines.append(row)
        lines.append('')
    return '\n'.join(lines)


def main():
    folder = ROOT/'runs'/datetime.now().strftime('%Y%m%d-%H%M%S-round2_7-qdii-cost-providers')
    files = ['engine/'+k+'.py' for k in ('round2_7','round2','simulator','interval_runner')]
    files += ['data/market_data.json','data/long_horizon_data.json']
    hashes = {k:digest(ROOT/k) for k in files}
    configs = dict(cases())
    config = dict(preset='Balanced', mode='A', samples=N, windows=WINDOW,
                  scenarios={part:{k:asdict(s) for k,s in group_cases.items()}
                             for part,group_cases in configs.items()},
                  queue_annual=.02, year_days=YEAR_DAYS, priority='strategic', roll=0,
                  operating_factor='(1-annual_fee/year_days)**calendar_days',
                  min_order=MIN_ORDER, confirmation=CONFIRM, monthly_savings_bounds=[2000,3000],
                  anchor_bounds=[.4,.6], riding_weights=[.5,.5],
                  bounds_percent_or_days=dict(zip(FIELDS,BOUNDS)),
                  policies=[dict(sample_id=n,savings=s,anchor=w,policy=asdict(p))
                            for n,p,s,w in policies()], sha256=hashes)
    with ProcessPoolExecutor(max_workers=4) as pool:
        groups = list(pool.map(group, [(w,k,v) for w in WINDOW for k,v in configs.items()]))
    if hashes != {k:digest(ROOT/k) for k in files}:
        raise RuntimeError('Inputs changed')
    content = report(groups)
    folder.mkdir(exist_ok=False)
    for key,obj in [('config',config),('metrics',dict(breakeven=breakeven(), groups=groups))]:
        (folder/f'{key}.json').write_text(json.dumps(obj,indent=2,allow_nan=False,default=str)+'\n',
                                          encoding='utf8')
    (folder/'report.md').write_text(content,encoding='utf8')
    print(folder)


if __name__ == '__main__':
    main()

