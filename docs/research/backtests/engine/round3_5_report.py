"""Publish a new Round 3.5 snapshot with paired asymmetric-cap comparisons."""
import argparse
import csv
import json
import os
from dataclasses import asdict
from datetime import datetime
from itertools import product
from pathlib import Path
from statistics import median

from round3_3 import RATE, SPREAD, JOINT, SHOCK, COST
from round3_4 import N, SEED, BASES, THRESHOLD
from round3_4_report import KEY, choose, score
from round3_5 import (ROOT, TARGETS, MIXES, PRIOR_MIXES, PROFILES, CORE, LOCAL, LIMITS,
                      PROD, FIELDS, STOP, samples, settings_for, jobs, variants, compute,
                      hashes, digest)


def analyze(groups):
    index = {tuple(g[k] for k in KEY): g for g in groups}
    if len(index) != len(groups) or set(index) != set(jobs()):
        raise ValueError('Incomplete matrix')
    for g in groups:
        if [p['sample_id'] for p in g['pairs']] != list(range(1, N+1)):
            raise ValueError('Unpaired sample IDs')
    picks = []
    for tier, limit in product(TARGETS, LIMITS):
        options = []
        for mix, profile in variants(tier):
            rows = [index[tier, w, limit, mix, profile] for w in CORE]
            result = score(rows)
            days = [p['base']['queue_completion_days'] for g in rows for p in g['pairs']
                    if p['base']['queue_completion_days'] is not None]
            result['median_days'] = median(days) if days else None
            if profile in PROFILES:
                options.append(result)
            else:
                production = result
        picks.append(dict(tier=tier, limit=limit, eligible=sum(v['passes'] for v in options),
                          Joint=choose(options), Original=choose([v for v in options
                                                               if v['mix'] in PRIOR_MIXES]),
                          Production=production, candidates=options))
    return picks


def report(picks):
    selected = [p for p in picks if p['Joint']]
    tilted = sum(p['Joint']['mix'] not in PRIOR_MIXES for p in selected)
    passed = sum(p['eligible'] for p in picks)
    prod = sum(p['Production']['passes'] for p in picks)
    lines = ['# Round 3.5 · 标普 500 与纳斯达克 100 独立日额度', '',
             f'135 个候选中有 {passed} 个通过联合压力门槛。9 组档位与额度中，'
             f'{len(selected)} 组有合格方案，其中 {tilted} 组选中新增的纳指偏重组合。'
             f'生产对照有 {prod} 组通过门槛。', '',
             '日额度按标普 / 纳指列示，单位为元。两桶余额不能互借，战略申购优先，'
             '战术申购使用各桶当日余量。全组从五种权益配比中选优，原组三种配比也在相同独立额度下重算。'
             '生产对照不参加选优。', '',
             '沿用 Round 3.4 的筛选顺序。R2 和 R3 的联合冲击配对 ΔMaxDD 中位数均须 ≤ 1 个百分点。'
             '合格者优先比较五窗内清完初始队列的样本数，再比较较高的年化收益和较低的最大回撤。'
             '窗口重叠，结论仅反映样本内筛选。', '',
             '清完天数为已清完样本的交易日中位数。年化 TWR 和最大回撤为五窗中位数的等权均值。'
             'Δ 为冲击减基准的回撤差（百分点），汇率列取两窗配对中位数的较大值。'
             'S2 列为两窗最大未付金额（元）。', '',
             '|档位 / 日额度|范围|权益 / 杠铃|清完 / 180|清完天数|年化|最大回撤|R2 Δ|R3 Δ|过线|汇率 Δ|S2 未付|',
             '|---|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|']
    for p in picks:
        for key, label in [('Joint', '全组'), ('Original', '原组'), ('Production', '生产')]:
            s = p[key]
            prefix = f"|{p['tier']} / {p['limit'].replace('_', '/')}|{label}|"
            if not s:
                lines.append(prefix+'无合格组合||||||||||')
                continue
            a, b = s['joint_dd']
            lines.append(prefix+f"{s['mix'][4:]} / {s['profile']}|{s['cleared']}|{s['median_days'] or '—'}|"
                         f"{s['cagr']:.3%}|{s['drawdown']:.3%}|{100*a:+.3f}|{100*b:+.3f}|"
                         f"{'是' if s['passes'] else '否'}|{100*s['fx_dd']:+.3f}|{s['unpaid']:,.0f}|")
    lines += ['', '## 复算口径', '',
              '权益权重依次为标普、纳指、第三桶。原组包括 LowQDII、Balanced、UserHigh。', '']
    for mix, weights in MIXES.items():
        lines.append(f"- {mix[4:]} 为 " + ' / '.join(f'{w:.0%}' for w in weights))
    lines += ['', 'W1、W2、W3 的第三桶为上证指数代理，R2、R3 为红利。每组按档复用 Round 3.4 的'
              ' 36 个 Halton 样本。生产对照使用 presets.py 的目标、杠铃和预留月数，权益采用 UserHigh，'
              '战术参数同样抽样。模式 A 初始 50 万元，月结余 2,500 元，月支出 5,000 元，'
              '队列年化 2%，申购费 0.12%，美股年费 0.65%。', '',
              '债券按季调仓，单边成本 5bp。R2、R3 分别在 2022-01-04 起模拟利率 +150bp 与利差 +100bp'
              ' 的一次联合冲击，另测美元下跌 15%（两只美股及 IEF）。S2 独立模拟 2022 年 1–6 月停收，'
              '3 月首交易日额外支出 1 万元，短债折价 2%。未付金额不从投资账户自动补足。', '',
              '[参数及全部候选评分](config.json) · [配对指标](metrics.json) · [逐样本结果](raw.csv)', '']
    return '\n'.join(lines)


def save(metrics, output=None):
    if metrics['sha256'] != hashes():
        raise RuntimeError('Inputs changed')
    picks = analyze(metrics['groups'])
    name = datetime.now().strftime('%Y%m%d-%H%M%S-round3_5-asymmetric-qdii-caps')
    dest = ROOT/'runs'/name
    folder = output/name if output else dest
    folder.mkdir()
    config = dict(run=name, mode='A', seed=SEED, bases=BASES, samples=N, targets=TARGETS,
                  mixes=MIXES, profiles=PROFILES, production=PROD, bucket_limits=LIMITS,
                  windows=CORE, stress_windows=LOCAL,
                  scenarios={n: asdict(settings_for(n)) for n in LIMITS},
                  tactical_templates={t: {i: asdict(p) for i, p in samples(t).items()} for t in TARGETS},
                  turnover_cost=COST, shock_date=str(SHOCK), rate_spread=JOINT,
                  rate_duration=RATE, spread_duration=SPREAD, fx=-.15, income_stop=STOP,
                  emergency_cny=10000, short_haircut=.02, max_paired_dd_increment=THRESHOLD,
                  recommendations=picks, sha256={**metrics['sha256'], **{
                      p.name: digest(p) for p in (Path(__file__), ROOT/'engine/round3_4_report.py')}})
    for filename, data, indent in [('config.json', config, 2), ('metrics.json', metrics, None)]:
        (folder/filename).write_text(json.dumps(data, indent=indent, allow_nan=False)+'\n', encoding='utf8')
    with (folder/'raw.csv').open('x', encoding='utf8', newline='') as f:
        writer = csv.DictWriter(f, KEY+('sp500_cap', 'ndx100_cap', 'sample_id', 'case')+FIELDS+
                                ('queue_completion_days', 'unpaid_cny', 'haircut_cny',
                                 'survival_breach_days', 'recovered'))
        writer.writeheader()
        for g in metrics['groups']:
            sp, ndx = LIMITS[g['limit']]
            for pair in g['pairs']:
                for case, data in pair.items():
                    if case != 'sample_id' and '-' not in case:
                        writer.writerow(dict(**{k:g[k] for k in KEY}, sp500_cap=sp, ndx100_cap=ndx,
                                             sample_id=pair['sample_id'], case=case, **data))
    (folder/'report.md').write_text(report(picks), encoding='utf8')
    manifest = ''.join(f'{digest(p)}  {p.name}\n' for p in sorted(folder.iterdir()))
    (folder/'SHA256SUMS').write_text(manifest, encoding='utf8')
    if folder != dest:
        dest.mkdir()
        for path in folder.iterdir():
            os.link(path, dest/path.name)
    passed = sum(p['eligible'] for p in picks)
    prod = sum(p['Production']['passes'] for p in picks)
    with (ROOT/'INDEX.md').open('a', encoding='utf8') as index:
        index.write(f'|Round 3.5 非对称 QDII 日额度|[{name}](runs/{name}/report.md)|'
                    f'基准 720 组，压力 864 组，各 36 样本|联合压力通过 {passed}/135，生产 {prod}/9|\n')
    print(dest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    save(compute(), args.output)
