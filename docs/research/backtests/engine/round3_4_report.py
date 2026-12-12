"""Publish a new Round 3.4 snapshot, optionally linking an external artifact directory."""
import argparse
import csv
import json
import os
from dataclasses import asdict
from datetime import datetime
from itertools import product
from pathlib import Path
from statistics import mean

from compare_runs import compare
from round3_3 import RATE, SPREAD, JOINT, SHOCK, COST
from round3_4 import (ROOT, TARGETS, MIXES, PROFILES, CORE, LOCAL, LIMITS, PROD, PRIOR,
                      N, SEED, BASES, THRESHOLD, FIELDS, STOP, samples, scenario, jobs,
                      variants, compute, hashes, digest, quantiles)

KEY = ('tier', 'window', 'limit', 'mix', 'profile')


def score(rows):
    def median(g, case, field):
        return g['summary'][case][field]['P50']
    local = [g for g in rows if g['window'] in LOCAL]
    dd = [median(g, 'joint-base', 'max_drawdown') for g in local]
    return dict(mix=rows[0]['mix'], profile=rows[0]['profile'],
                cleared=sum(g['summary']['cleared'] for g in rows),
                cagr=mean(median(g, 'base', 'annual_twr') for g in rows),
                drawdown=mean(median(g, 'base', 'max_drawdown') for g in rows),
                joint_dd=dd, passes=max(dd) <= THRESHOLD,
                fx_dd=max(median(g, 'fx-base', 'max_drawdown') for g in local),
                unpaid=max(p['S2']['unpaid_cny'] for g in local for p in g['pairs']))


def choose(options):
    return max((s for s in options if s['passes']),
               key=lambda s: (s['cleared'], s['cagr'], -s['drawdown']), default=None)


def analyze(groups):
    index = {tuple(g[k] for k in KEY): g for g in groups}
    if len(index) != len(groups) or set(index) != set(jobs()):
        raise ValueError('Incomplete matrix')
    for g in groups:
        if [p['sample_id'] for p in g['pairs']] != list(range(1, N+1)):
            raise ValueError('Unpaired sample IDs')
    prior = json.loads(PRIOR.read_text(encoding='utf8'))['recommendations']
    picks = []
    comparisons = {'Round3_3': [], 'Production': []}
    for tier, limit in product(TARGETS, LIMITS):
        def matrix(mix, profile):
            return [index[tier, w, limit, mix, profile] for w in CORE]
        scores = {(m, b): score(matrix(m, b)) for m, b in variants(tier)}
        options = [v for (m, b), v in scores.items() if b in PROFILES]
        best = choose(options)
        prev = prior[tier]
        refs = dict(Round3_3=scores[prev['equity'][str(limit)]['mix'], prev['profile']],
                    Production=scores['Mix_UserHigh', 'Prod_'+tier])
        picks.append(dict(tier=tier, limit=limit, eligible=sum(v['passes'] for v in options),
                          Joint=best, **refs))
        if not best:
            continue
        for name, ref in refs.items():
            for g, h in zip(matrix(best['mix'], best['profile']), matrix(ref['mix'], ref['profile'])):
                delta = {k: quantiles([a['base'][k]-b['base'][k]
                                       for a, b in zip(g['pairs'], h['pairs'])]) for k in FIELDS}
                comparisons[name].append(dict(regime=g['window'].split('_')[0], preset=f'{tier}/{limit}',
                                              summary=dict(strategy=g['summary']['base'],
                                                           pure=h['summary']['base'], delta=delta)))
    return picks, comparisons


def report(picks, files):
    selected = [p for p in picks if p['Joint']]
    passed = sum(p['eligible'] for p in picks)
    old = sum(p['Round3_3']['passes'] for p in picks)
    prod = sum(p['Production']['passes'] for p in picks)
    higher = sum(p['Joint']['cagr'] > p['Production']['cagr'] for p in selected)
    lower = sum(p['Joint']['drawdown'] < p['Production']['drawdown'] for p in selected)
    lines = ['# Round 3.4 · 三档联合校准与压力测试', '',
             f'81 个候选中有 {passed} 个通过联合压力门槛。按档位与日限额统计，联合方案、上轮推荐、'
             f'生产预设分别通过 {len(selected)}/9、{old}/9、{prod}/9。相较生产预设，联合方案在'
             f' {higher} 组年化收益更高，在 {lower} 组平均最大回撤更小。', '',
             '每档每限额独立选优。先要求 R2 和 R3 的联合冲击配对 ΔMaxDD 中位数各 ≤ 1 个百分点，'
             '再依次比较五窗清完队列的样本总数、五窗等权平均年化 TWR 中位数、较低的平均回撤中位数。'
             '生产预设仅作对照。窗口重叠，结果属于样本内筛选。', '',
             '下表收益和回撤为五窗中位数的均值。后三列 Δ 为冲击减基准，单位为百分点，正数表示回撤扩大。'
             '汇率列取两窗较高的配对中位数。S2 列为两窗所有样本最大未付金额（元）。', '',
             '|档位 / 日限额|方案|权益 / 杠铃|清完 / 180|年化|最大回撤均值|R2 Δ|R3 Δ|过线|汇率 Δ|S2 未付|',
             '|---|---|---|---:|---:|---:|---:|---:|---|---:|---:|']
    for p in picks:
        for name in ('Joint', 'Round3_3', 'Production'):
            s = p[name]
            label = f"|{p['tier']} / {p['limit']}|{name}|"
            if not s:
                lines.append(label+'无合格组合|||||||||')
                continue
            a, b = s['joint_dd']
            lines.append(label+f"{s['mix'][4:]} / {s['profile']}|{s['cleared']}|{s['cagr']:.3%}|"
                         f"{s['drawdown']:.3%}|{100*a:+.3f}|{100*b:+.3f}|{'是' if s['passes'] else '否'}|"
                         f"{100*s['fx_dd']:+.3f}|{s['unpaid']:,.0f}|")
    lines += ['', '## 复算口径', '',
              '沿用模式 A、初始 50 万元、月结余 2,500 元、月支出 5,000 元、队列年化 2%、'
              '申购费 0.12%、美股年费 0.65%。36 个 Halton 点从 31033 起，按档映射战术区间。'
              'Round3_3 按旧快照推荐重新联测。Production 使用源码目标、下限、杠铃及预留月数'
              '（保守 8，其他 6），权益 50/25/25。共同抽样战术分流，未固定生产的 5%，不代表实盘。', '',
              '债券按季调仓，单边成本 5bp。W 使用现金与 IEF 代理，权益第三桶为上证指数。'
              'R 使用现金 ETF、bond_5y 与滞后 IEF，权益第三桶为红利。'
              'R2、R3 分别从 2022-01-04 起施加利率 +150bp 与利差 +100bp 的一次联合损失，'
              '另测美元下跌 15%（两只美股及 IEF）。S2 独立模拟 2022 年 1–6 月停收，3 月首交易日'
              '额外支出 1 万元，短债折价 2%。未付金额不从投资账户自动补足。', '',
              '## 逐窗配对差', '', '两列分别为联合最优减上轮推荐、减生产预设。年化与回撤使用小数，期末金额单位为元。', '']
    for field in FIELDS:
        lines.extend(compare(files, metric=field))
        lines.append('')
    return '\n'.join(lines)


def save(metrics, output=None):
    if metrics['sha256'] != hashes():
        raise RuntimeError('Inputs changed')
    picks, comparisons = analyze(metrics['groups'])
    name = datetime.now().strftime('%Y%m%d-%H%M%S-round3_4-joint-stress')
    dest = ROOT/'runs'/name
    folder = output/name if output else dest
    folder.mkdir()
    config = dict(run=name, mode='A', seed=SEED, bases=BASES, samples=N, targets=TARGETS,
                  mixes=MIXES, profiles=PROFILES, production=PROD, prior=PRIOR.parent.name,
                  scenarios={n: asdict(scenario(n)) for n in LIMITS},
                  tactical_templates={t: {i: asdict(p) for i, p in samples(t).items()} for t in TARGETS},
                  turnover_cost=COST, shock_date=str(SHOCK), rate_spread=JOINT,
                  rate_duration=RATE, spread_duration=SPREAD, fx=-.15, income_stop=STOP,
                  emergency_cny=10000, short_haircut=.02, max_paired_dd_increment=THRESHOLD,
                  recommendations=picks, sha256={**metrics['sha256'], Path(__file__).name:digest(Path(__file__))})

    def write(filename, data, indent=None):
        path = folder/filename
        path.write_text(json.dumps(data, indent=indent, allow_nan=False)+'\n', encoding='utf8')
        return path

    write('config.json', config, 2)
    write('metrics.json', metrics)
    files = [write('vs_'+key+'.json', dict(groups=value)) for key, value in comparisons.items()]
    with (folder/'raw.csv').open('x', encoding='utf8', newline='') as f:
        writer = csv.DictWriter(f, KEY+('sample_id', 'case')+FIELDS+
                                ('queue_completion_days', 'unpaid_cny', 'haircut_cny',
                                 'survival_breach_days', 'recovered'))
        writer.writeheader()
        for g in metrics['groups']:
            for pair in g['pairs']:
                for case, data in pair.items():
                    if case != 'sample_id' and '-' not in case:
                        writer.writerow(dict(**{k:g[k] for k in KEY}, sample_id=pair['sample_id'],
                                             case=case, **data))
    (folder/'report.md').write_text(report(picks, files), encoding='utf8')
    manifest = ''.join(f'{digest(p)}  {p.name}\n' for p in sorted(folder.iterdir()))
    (folder/'SHA256SUMS').write_text(manifest, encoding='utf8')
    if folder != dest:
        dest.mkdir()
        for path in folder.iterdir():
            os.link(path, dest/path.name)
    wins = [sum(g['summary']['delta']['final_cny']['P50'] > 0 for g in rows)
            for rows in comparisons.values()]
    count = len(comparisons['Production'])
    with (ROOT/'INDEX.md').open('a', encoding='utf8') as index:
        index.write(f'|Round 3.4 联合校准与压力测试|[{name}](runs/{name}/report.md)|'
                    f'基准 450 组，压力 540 组，各 36 样本|联合−3.3 {wins[0]}/{count}，'
                    f'联合−生产 {wins[1]}/{count}|\n')
    print(dest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    save(compute(), args.output)
