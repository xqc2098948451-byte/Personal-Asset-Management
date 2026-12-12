"""Generate the Round 3.3 snapshot and append its index row."""
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from round3_3 import (ROOT, TARGETS, LIMITS, MIXES, PROFILES, RATE, SPREAD, JOINT, SHOCK,
                      COST, N, SEED, compute, inputs, sensitivity, scenario, digest)


def median(group, case, field):
    return group['summary'][case][field]['P50']


def tenor(weights):
    # Linear interpolation at duration-equivalent yield nodes.
    s, m, l = weights
    return {'6M':s, '3Y':m/2, '5Y':m/2, '7Y':l*5/6, '10Y':l/6}


def calibrate(groups, tier):
    subset = [g for g in groups if g['tier'] == tier]
    choices = {}
    for limit in LIMITS:
        def score(mix):
            rows = [g for g in subset if g['part'] == 'A' and g['limit'] == limit
                    and g['variant'] == mix]
            return (sum(g['summary']['cleared'] for g in rows),
                    sum(median(g, 'hold', 'annual_twr') for g in rows)/len(rows))
        best = max(MIXES, key=score)
        count, mean = score(best)
        choices[limit] = dict(mix=best, cleared=count, mean_cagr=mean)
    crisis = next(g for g in subset if g['part'] == 'GFC')
    penalty = {k:max(median(g, 'joint-base', 'max_drawdown') for g in subset
                     if g['part'] == 'B' and g['variant'] == k) for k in PROFILES}
    selected = max((k for k in PROFILES if penalty[k] <= .01),
                   key=lambda k:median(crisis, k+'-Cash', 'twr_2008'))
    weights = PROFILES[selected]
    target = round(sensitivity(weights)['rate_duration'], 3)
    return dict(equity=choices, profile=selected, worst_dd_increment=penalty,
                bond={'duration':dict(target=target, lower=round(target-.25, 3),
                                      upper=round(target+.25, 3)),
                      'benchmark':{'tenor':tenor(weights)}})


def report(groups, picks):
    lines = ['# Round 3.3 · 权益限额与债券久期', '',
             '初始 50 万元，月支出 5,000 元，预留六个月，月净结余 2,500 元。模式 A 战术只买不卖。'
             'Q1 队列年化 2%，A_LowFee 申购 0.12%，美股年费 0.65%。每档沿用 36 组配对战术参数，'
             '固定战略股债金目标为保守 25/65/10、平衡 50/40/10、进取 70/20/10。'
             '目标作用于战略资金，预留、战术分流与行情漂移会改变实际占比。', '',
             '## 分档结果', '',
             '权益先按四窗清完样本总数排序，同数取四窗等权平均 TWR CAGR 中位数最高者。'
             '括号内为清完数 / 144。窗口重叠，不能视作独立试验。'
             '债券要求 R2、R3 各自配对回撤增量中位数均不超过 1 个百分点，再取 2008 年收益改善最大者。'
             '阈值和目标上下各 0.25 年的监控带为本轮研究假设，未对边界单独回测。', '',
             '|档位|100 元|300 元|1,000 元|杠铃|bond.duration 目标 [下限, 上限] 年|bond.benchmark.tenor 6M / 3Y / 5Y / 7Y / 10Y (%)|',
             '|---|---|---|---|---|---|---|']
    for tier, pick in picks.items():
        d = pick['bond']['duration']
        nodes = pick['bond']['benchmark']['tenor']
        eq = '|'.join(f"{v['mix'][4:]} ({v['cleared']}/144)" for v in pick['equity'].values())
        weights = ' / '.join(f'{v*100:.2f}' for v in nodes.values())
        lines.append(f"|{tier}|{eq}|{pick['profile']}|{d['target']} [{d['lower']}, {d['upper']}]|{weights}|")
    lines += ['', '期限基准用短中长权重分别映射到 0.5、4、7.5 年等效节点，4 年在 3/5 年间各半，'
              '7.5 年在 7/10 年间按 5:1 插值。加权节点年数等于目标久期。仅作收益率曲线代理，'
              '未取得逐券现金流，实际到期期限与修正久期可能不同。两部分独立校准，未联测组合。', '',
              '## A · 战略权益新增资金', '',
              '按标普 / 纳指 / 境内顺序，Mix_LowQDII 为 35/15/50，Mix_Balanced 为 45/20/35，'
              'Mix_UserHigh 为 50/25/25。债券每日 50/25/25，骑乘加成为零。'
              'W1/W3 用 SPY、QQQ 和上证综指，境内腿无法代表红利。R2 用境内 ETF 与 dividend，'
              'LV 仅取 R2 与 dividend_lv 自 2019 年起的共同交易日并替换境内腿。', '',
              '表内为中位数，回撤用正损失表示。首日算第 1 日，标普优先与纳指共享限额，'
              '逐腿累计战略成交覆盖首日本金才算清完，不含确认等待。追加资金可能占用额度。'
              '未清样本排在已清之后，分位点涉及未清时记为 —。', '']
    for window, (start, end, days) in {g['window']:(g['start'], g['end'], g['days']) for g in groups}.items():
        lines.append(f'- {window}　{start} 至 {end}，{days} 交易日')
    lines += ['', '|档位|窗|日限|Mix|期末净资产（元）|TWR CAGR|MaxDD|清完交易日|清完数 / 36|',
              '|---|---|---:|---|---:|---:|---:|---:|---:|']
    for g in groups:
        if g['part'] != 'A':
            continue
        s = g['summary']
        q = s['queue_completion_days']['P50']
        name = 'LV' if 'dividend_lv' in g['window'] else g['window'][:2]
        lines.append(f"|{g['tier']}|{name}|{g['limit']}|{g['variant'][4:]}|"
                     f"{median(g,'hold','final_cny'):,.0f}|{median(g,'hold','annual_twr'):.2%}|"
                     f"{median(g,'hold','max_drawdown'):.2%}|{q if q is not None else '—'}|{s['cleared']}|")
    lines += ['', '## B · 债券压力与危机对照', '',
              '固定 Mix_Balanced、日限 1,000 元。沿用季度再平衡和单边换手 5bp。'
              'R 短中长为现金 ETF、五年债代理、前一共同交易日人民币计价 IEF。'
              '2022-01-04 起一次性下调价格，利率 +150bp 作用于全仓，利差 +100bp 仅作用于中长端，'
              '按一阶久期线性相加。利差为假设风险暴露，非 IEF 实测信用风险。'
              '下表为目标权重静态损失，实际冲击按当日漂移权重计入。', '',
              '|杠铃|短中长 %|利率久期 年|利差久期 年|利率损失|利差损失|合计|保守 / 平衡 / 进取战略组合损失|',
              '|---|---|---:|---:|---:|---:|---:|---|']
    for k, w in PROFILES.items():
        a = sensitivity(w)
        loss = ' / '.join(f"{b*a['joint_loss']:.3%}" for _, b, _ in TARGETS.values())
        lines.append(f"|{k}|{'/'.join(str(round(x*100)) for x in w)}|{a['rate_duration']:.3f}|"
                     f"{a['spread_duration']:.3f}|{a['rate_loss']:.4%}|{a['spread_loss']:.4%}|{a['joint_loss']:.4%}|{loss}|")
    lines += ['', '|档位|窗|杠铃|基准 CAGR|联合 CAGR|基准 MaxDD|联合 MaxDD|配对 ΔDD（百分点）|',
              '|---|---|---|---:|---:|---:|---:|---:|']
    for g in groups:
        if g['part'] == 'B':
            values = '|'.join(f'{median(g,c,f):.3%}' for f in ('annual_twr','max_drawdown') for c in ('base','joint'))
            lines.append(f"|{g['tier']}|{g['window'][:2]}|{g['variant']}|{values}|{100*median(g,'joint-base','max_drawdown'):+.3f}|")
    lines += ['', '### W1 · 2008 年', '',
              '从 W1 起点持有，以上年最后收盘为基点，剔除净流入。W 短端为零息现金，中端每日一半现金一半 IEF，'
              '长端为人民币计价 IEF。对照组将债券全换为零息现金。正收益差代表对冲收益，正回撤差代表损失扩大。'
              '各档全年收益均改善，但年内最大回撤略有扩大。', '',
              '|档位|杠铃|全年 TWR|年内 MaxDD|配对收益差（百分点）|配对回撤差（百分点）|',
              '|---|---|---:|---:|---:|---:|']
    for g in groups:
        if g['part'] == 'GFC':
            for k in ('Cash', *PROFILES):
                delta = '—|—' if k == 'Cash' else '|'.join(f"{100*median(g,k+'-Cash',f):+.3f}" for f in ('twr_2008','maxdd_2008'))
                lines.append(f"|{g['tier']}|{k}|{median(g,k,'twr_2008'):.3%}|{median(g,k,'maxdd_2008'):.3%}|{delta}|")
    return '\n'.join(lines)+'\n'


def save(metrics):
    if metrics['sha256'] != inputs():
        raise RuntimeError('Inputs changed')
    groups = metrics['groups']
    picks = {tier:calibrate(groups, tier) for tier in TARGETS}
    name = datetime.now().strftime('%Y%m%d-%H%M%S-round3_3-subbuckets-duration')
    config = dict(run=name, mode='A', seed=SEED, samples=N, targets=TARGETS, mixes=MIXES,
                  scenarios={n:asdict(scenario(n)) for n in LIMITS}, queue_yield=.02,
                  A_daily_weights=[.50,.25,.25], B_mix='Mix_Balanced', B_limit=1000,
                  B_quarterly_weights=PROFILES, turnover_cost=COST, shock_date=str(SHOCK),
                  rate_spread_shocks=JOINT, rate_durations=RATE, spread_durations=SPREAD,
                  sensitivity={k:sensitivity(w) for k,w in PROFILES.items()},
                  max_paired_dd_increment=.01, duration_band=.25, recommendations=picks,
                  sha256={**inputs(), Path(__file__).name:digest(Path(__file__))})
    files = {'report.md':report(groups,picks)}
    for key, data in [('config',config), ('metrics',metrics)]:
        files[key+'.json'] = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+'\n'
    dest = ROOT/'runs'/name
    dest.mkdir()
    for key, content in files.items():
        (dest/key).write_text(content, encoding='utf-8')
    with (ROOT/'INDEX.md').open('a', encoding='utf-8') as index:
        index.write(f'|Round 3.3 权益子桶与久期|[{name}](runs/{name}/report.md)|权益 108 组，联合压力 18 组，危机 3 组，各 36 样本|2008 年杠铃相对现金收益改善 9/9，回撤改善 0/9|\n')
    print(name)


if __name__ == '__main__':
    save(compute())
