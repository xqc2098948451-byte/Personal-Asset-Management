"""Summarize full-factor paired paths, then publish an append-only Round 3.7 run."""
import argparse
import csv
import json
from dataclasses import asdict
from datetime import datetime
from itertools import product
from pathlib import Path
from shutil import copyfile
from statistics import mean

import round3_7 as r
from round3_3 import JOINT, RATE, SPREAD, SHOCK, COST, sensitivity

ARMS = tuple(product((r.PARK, 0.), (True, False)))
BASE = list(product(r.LIMITS, r.CORE))


def summarize(index, arm, windows=r.CORE):
    rows = [index[limit, w, *arm, 'base'] for limit, w in product(r.LIMITS, windows)]
    days = [a['queue_completion_days'] for a in rows if a['queue_completion_days'] is not None]
    return dict(annual_twr=mean(a['annual_twr'] for a in rows),
                max_drawdown=max(a['max_drawdown'] for a in rows),
                us_max=max(a['us_max'] for a in rows),
                exceeded=sum(a['us_max'] > r.CAP for a in rows),
                cleared=len(days), queue_completion_days=max(days, default=None),
                switches=sum(a['switches'] for a in rows),
                switch_cost_cny=mean(a['switch_cost_cny'] for a in rows))


def score(key, index):
    arm = ARMS[0]
    base = summarize(index, arm)
    joint, fx = {}, {}
    for w in r.LOCAL:
        def deltas(case, metric):
            return [index[l, w, *arm, case][metric]-index[l, w, *arm, 'base'][metric]
                    for l in r.LIMITS]

        joint[w] = max(deltas('joint', 'max_drawdown'))
        fx[w] = min(deltas('fx', 'annual_twr'))
    gaps = {(index[l, w, *arm, 'S2']['unpaid_cny'], index[l, w, *arm, 'S2']['gap'])
            for l, w in product(r.LIMITS, r.LOCAL)}
    if len(gaps) != 1:
        raise ValueError('Inconsistent emergency cash flows')
    unpaid, gap = gaps.pop()
    alerts = {}
    for t in r.GRID[key[0]][-1]:
        alerts[t] = {}
        for w in r.CORE:
            counts = [index[l, w, *arm, 'base'][f'alert_{-t}'] for l in r.LIMITS]
            alerts[t][w] = [sum(n > 0 for n in counts), sum(counts)]
    return dict(zip(r.KEY, key)) | dict(**base, joint=joint, fx_twr=fx,
        passes=max(joint.values()) <= r.THRESHOLD+1e-12, unpaid_cny=unpaid, gap=gap, alerts=alerts)


def analyze(rows):
    groups = {}
    for a in rows:
        key = tuple(a[k] for k in r.KEY)
        pair = tuple(a[k] for k in ('limit', 'window', 'tact_split', 'capped', 'case'))
        idx = groups.setdefault(key, {})
        if pair in idx or (a['capped'] and a['us_max'] > r.CAP):
            raise ValueError('Duplicate or out-of-bound path')
        idx[pair] = a
    expected = {(t, e, '/'.join(map(str, m)), p, n) for t, e, m, p, n in r.designs()}
    pairs = {(l, w, *arm, c) for l, w in BASE for arm in ARMS
             for c in (('base', 'joint', 'fx', 'S2') if w in r.LOCAL else ('base',))}
    if groups.keys() != expected or any(idx.keys() != pairs for idx in groups.values()):
        raise ValueError('Incomplete matrix')
    scores = [score(k, idx) for k, idx in groups.items()]
    return scores, groups

def choose(scores):
    eligible = [x for x in scores if x['passes'] and x['cleared'] == len(BASE)]
    gap = min(x['gap'] for x in eligible)
    eligible = [x for x in eligible if x['gap'] == gap]
    best = min(eligible, key=lambda x: (-x['annual_twr'], x['max_drawdown'], x['queue_completion_days']))

    def priority(t):
        counts = best['alerts'][t].values()
        return -sum(a for a, b in counts), sum(b for a, b in counts), -t

    return eligible, best, min(best['alerts'], key=priority)


def bounds(values):
    values = list(values)
    return [min(values), max(values)]


def intervals(eligible):
    mixes = sorted({x['mix'] for x in eligible})
    profiles = [p for p in r.PROFILES if any(a['profile'] == p for a in eligible)]
    durations = [sensitivity(r.PROFILES[p])['rate_duration'] for p in profiles]
    return dict(equity=bounds(x['equity'] for x in eligible),
                bond=bounds(90-x['equity'] for x in eligible), gold=[10, 10],
                mixes=mixes, sub_buckets=[bounds(int(m.split('/')[i]) for m in mixes) for i in range(3)],
                profiles=profiles, duration=bounds(durations),
                barbell=[bounds(round(100*r.PROFILES[p][i]) for p in profiles) for i in range(3)],
                reserve_months=bounds(x['reserve_months'] for x in eligible),
                threshold=bounds(eligible[0]['alerts']))


def metrics_for(rows):
    scores, groups = analyze(rows)
    tiers = {}
    for tier in r.GRID:
        subset = [a for a in scores if a['tier'] == tier]
        eligible, best, alert = choose(subset)
        idx = groups[tuple(best[k] for k in r.KEY)]
        gaps = {a['reserve_months']: [round(a['unpaid_cny'], 2), round(a['gap'], 8)] for a in subset}
        arms = [dict(tact_split=s, capped=c, **summarize(idx, (s, c))) for s, c in ARMS]
        tiers[tier] = dict(tested=len(subset), passed=sum(x['passes'] for x in subset),
                           qualified=len(eligible), intervals=intervals(eligible), default=best,
                           threshold=alert, arms=arms, s2=gaps,
                           paths=[x for x in idx.values() if x['capped'] and x['tact_split'] == r.PARK])
    return dict(simulations=len(rows), tiers=tiers, scores=scores)


def report(metrics):
    lines = [
        '# Round 3.7 ｜ 纯战略定投与美股合并上限', '',
        f"{len(metrics['scores'])} 个离散组合，共 {metrics['simulations']:,} 条路径。"
        '每组覆盖 3 对标普/纳指独立日额度、5 个窗口及两种分流 × 两种上限。R2、R3 各另做三种独立压力。', '',
        '## 选择方法与边界', '',
        '- 以 95/5 且封顶为主方案。对每组要求 6 条配对联合冲击的最大回撤增量均 ≤1 个百分点，'
        '15 条基准路径均清空首笔美股本金队列。再保留档内 S2 缺口最小的组合，得到推荐区间。'
        '各列是离散组合的投影，不能任意交叉。权益与债券之和固定 90%。',
        '- 在上述集合内按 15 条路径等权平均 annual_twr 最大选默认，同分取最坏回撤较小、最慢清队较快者。'
        '告警只观察净值回撤，恢复到阈值以上再下穿另计。先最大化告警覆盖路径数，再最小化次数，同分取较早预警。'
        '这些排序是本轮研究假设。重叠窗口并非独立样本，结果只代表样本内表现。',
        '- 初始 50 万，月结余 2,500，先补生活储备。其余资金首日及每月首交易日固定分流，'
        '战略按目标下方 5 个百分点优先补仓，5% 独立按自然日年化 2% 复利，不抄底、不抵 S2。'
        '100/0 对照全投战略。美股待购款另按 2% 计息，最低申购 100，申购费 0.12%，美股年费 0.65%。',
        '- 美股占比按收盘已投资标普和纳指市值除以全部已投资权益，排除待购款。'
        '被动漂移也受限，超限按市值比例卖出美股并转境内权益，计卖费 0.5% 和买费 0.12%。'
        '这是同日可分割调仓假设，忽略转换最低金额、确认和结算时滞，实盘可能短时越限。'
        '转换不占申购额度，已成交本金不重新排队。',
        '- 2022-01-04 起联合冲击为利率 +150bp、利差 +100bp，按分段久期一次重估。'
        '美元 −15% 另作用于两项美股与长债代理。S2 为 2022 年 1–6 月断收，每月 5,000，3 月另付 10,000，'
        '先用两个月现金再用短债（折价 2%）。缺口率以 40,000 为分母。',
        '- 下表回撤均为正损失幅度。汇总取最坏 max_drawdown、最高美股占比、最慢 queue_completion_days'
        '（首笔本金全部成交所需交易日，含首日）。Δ 为冲击减基准，单位为百分点。完整精度见 JSON 和 CSV。', '',
        '|档位|平均年化 TWR|最大回撤|清队日|S2 未付元 / 缺口|R2 ΔDD|R3 ΔDD|美股最高|',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
    for tier, info in metrics['tiers'].items():
        a = info['default']
        d, e = a['joint'].values()
        lines.append(f"|{tier}|{a['annual_twr']:.6%}|{a['max_drawdown']:.6%}|{a['queue_completion_days']}|"
                     f"{a['unpaid_cny']:,.2f} / {a['gap']:.2%}|{100*d:+.6f}|{100*e:+.6f}|{a['us_max']:.6%}|")
    lines += ['', '**进取档未实现 S2 全额覆盖。** 8 个月仍缺 600 元（1.50%）。'
              '本轮未在该档测试更长储备。各档告警都是提醒，无法限制最终回撤。']
    for tier, info in metrics['tiers'].items():
        a, b = info['default'], info['intervals']
        profile = a['profile']
        dur = sensitivity(r.PROFILES[profile])['rate_duration']
        lines += ['', f'## {tier}', '',
                  f"联合门槛通过 {info['passed']}/{info['tested']}，再筛清队与缺口后保留 {info['qualified']} 组。", '',
                  '|参数|推荐范围 [最小, 最大]|默认|', '|---|---|---|',
                  f"|权益 / 债券 / 黄金 %|{b['equity']} / {b['bond']} / {b['gold']}|{a['equity']}/{90-a['equity']}/10|",
                  f"|标普 / 纳指 / 境内 %|{' / '.join(map(str, b['sub_buckets']))}|{a['mix']}|",
                  f"|短 / 中 / 长债 %|{' / '.join(map(str, b['barbell']))}|{profile} {'/'.join(str(round(x*100)) for x in r.PROFILES[profile])}|",
                  f"|利率久期（年）|{[round(x, 3) for x in b['duration']]}|{dur:.3f}|",
                  f"|储备（月）|{b['reserve_months']}|{a['reserve_months']}|",
                  f"|回撤告警 %|{b['threshold']}|{info['threshold']}|", '',
                  f"可选权益组合为 {'、'.join(b['mixes'])}。可选杠铃为 {'、'.join(b['profiles'])}。"
                  f"告警候选为 {list(a['alerts'])}%。", '',
                  'S2 各储备结果为 '+'，'.join(f'{m} 月未付 {v:,.2f} 元（{g:.2%}）' for m, (v, g) in info['s2'].items())+'。', '',
                  '### 同一默认参数的四组对照', '',
                  '|分流|上限|年化 TWR|最大回撤|美股峰值|越限路径|清队路径|最慢已清日|转换总次数|路径平均转换费（元）|',
                  '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|']
        for x in info['arms']:
            lines.append(f"|{'95/5' if x['tact_split'] else '100/0'}|{'75%' if x['capped'] else '无'}|"
                         f"{x['annual_twr']:.6%}|{x['max_drawdown']:.6%}|{x['us_max']:.6%}|"
                         f"{x['exceeded']}/15|{x['cleared']}/15|{x['queue_completion_days']}|{x['switches']}|{x['switch_cost_cny']:.2f}|")
        for label, other in zip(('95/5 封顶相对无上限', '封顶下 95/5 相对 100/0'), info['arms'][1:3]):
            lines += ['', f"{label}，平均年化变化 {100*(a['annual_twr']-other['annual_twr']):+.6f} 个百分点，"
                      f"最坏回撤变化 {100*(a['max_drawdown']-other['max_drawdown']):+.6f} 个百分点，"
                      f"最慢已清队列变化 {a['queue_completion_days']-other['queue_completion_days']:+d} 个交易日。"]
        lines += ['', '### 默认参数告警（触发路径数 / 下穿次数，每窗 3 条路径）', '',
                  '|阈值|W1|W2|W3|R2|R3|', '|---|---|---|---|---|---|']
        for t, windows in a['alerts'].items():
            lines.append(f'|{t}%|'+''.join(f'{n}/{hits}|' for n, hits in windows.values()))
        lines += ['', '### 95/5 封顶默认逐路径结果', '',
                  '|窗口|日额度|年化 TWR|最大回撤|清队日|美股最高|联合 ΔDD|汇率 ΔTWR|汇率 ΔDD|',
                  '|---|---|---:|---:|---:|---:|---:|---:|---:|']
        paths = {(p['window'], p['limit'], p['case']): p for p in info['paths']}
        for w, l in product(r.CORE, r.LIMITS):
            x = paths[w, l, 'base']
            diffs = [f"{100*(paths[w, l, c][f]-x[f]):+.6f}" if w in r.LOCAL else '—'
                     for c, f in [('joint', 'max_drawdown'), ('fx', 'annual_twr'), ('fx', 'max_drawdown')]]
            lines.append(f"|{w[:2]}|{l.replace('_', '/')}|{x['annual_twr']:.6%}|{x['max_drawdown']:.6%}|"
                         f"{x['queue_completion_days']}|{x['us_max']:.6%}|"+'|'.join(diffs)+'|')
    return '\n'.join(lines+['', '[配置](config.json) · [全部评分](metrics.json) · [逐路径结果](raw.csv)', ''])


def save(data, output):
    if data['sha256'] != r.fingerprints():
        raise RuntimeError('Inputs changed before publication')
    rows = data['rows']
    metrics = metrics_for(rows)
    body = report(metrics)
    name = datetime.now().strftime('%Y%m%d-%H%M%S-round3_7-strategic-ranges-us-cap')
    folder = output/name
    dest = r.ROOT/'runs'/name
    windows = {}
    for w in r.CORE:
        path = r.paths(w, r.PROFILES['Short'])['base']
        windows[w] = dict(start=str(path[0][0]), end=str(path[-1][0]), sessions=len(path))
    config = dict(run=name, sha256=data['sha256'], grid_fields=['equity_pct', 'profile', 'months', 'alert_pct'],
                  grid=r.GRID, mixes_pct=r.MIXES, profiles=r.PROFILES, gold_pct=10, lower_offset_pp=5,
                  bucket_limits=r.LIMITS, scenarios={k: asdict(r.settings_for(k)) for k in r.LIMITS},
                  windows=windows, stress_windows=r.LOCAL, tact_split=[r.PARK, 0],
                  parked_rate=r.YIELD, tactical_orders=False, us_cap=[r.CAP, None],
                  switch_sell_fee=r.SELL_FEE, min_order=r.MIN_ORDER, turnover_cost=COST,
                  shock_date=str(SHOCK), rate_spread=JOINT, rate_duration=RATE, spread_duration=SPREAD,
                  fx=-.15, max_paired_dd_increment=r.THRESHOLD, income_stop=r.STOP,
                  emergency_month=r.STOP[2], emergency_cny=r.EXTRA, short_haircut=r.HAIRCUT)
    folder.mkdir()
    for filename, obj in [('config.json', config), ('metrics.json', metrics)]:
        (folder/filename).write_text(json.dumps(obj, allow_nan=False, indent=2)+'\n', encoding='utf8')
    with (folder/'raw.csv').open('x', encoding='utf8', newline='') as f:
        writer = csv.DictWriter(f, list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)
    (folder/'report.md').write_text(body, encoding='utf8')
    manifest = ''.join(f'{r.digest(p)}  {p.name}\n' for p in sorted(folder.iterdir()))
    (folder/'SHA256SUMS').write_text(manifest, encoding='utf8')
    if dest.resolve() != folder.resolve():
        dest.mkdir()
        for path in folder.iterdir():
            copyfile(path, dest/path.name)
            if r.digest(path) != r.digest(dest/path.name):
                raise RuntimeError('Copy mismatch')
    passed = sum(x['passes'] for x in metrics['scores'])
    with (r.ROOT/'INDEX.md').open('a', encoding='utf8') as f:
        f.write(f'|Round 3.7 纯战略区间与美股上限|[{name}](runs/{name}/report.md)|'
                f"{len(rows)} 条路径，四组配对|联合压力通过 {passed}/{len(metrics['scores'])}，进取档 8 个月仍缺 1.50%|\n")
    print(folder)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    save(r.compute(), args.output)
