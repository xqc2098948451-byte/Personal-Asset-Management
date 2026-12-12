"""Summarize paired Round 3.6 paths and publish a new immutable snapshot."""
import argparse
import csv
import json
import os
from dataclasses import asdict
from datetime import datetime
from itertools import product
from pathlib import Path
from statistics import mean, median

from round3_3 import JOINT, RATE, SPREAD, SHOCK, COST
from round3_4 import SEED, BASES
import round3_6 as r

PRIOR = r.ROOT/'runs/20261212-181047-round3_5-asymmetric-qdii-caps/raw.csv'
KEY = ('tier', 'profile', 'limit', 'window', 'sample_id', 'variant', 'case')


def baseline(tier):
    return 'E50M6' if tier == 'Balanced' else 'E70M6'


def validate(rows):
    index = {tuple(row[k] for k in KEY): row for row in rows}
    expected = set()
    for job in r.jobs():
        for variant, _, _ in r.designs(job[0]):
            expected.add((*job, variant, 'base'))
            if job[3] in r.LOCAL:
                expected.add((*job, variant, 'joint'))
                if variant.startswith('E'):
                    expected.add((*job, variant, 'S2'))
    if len(index) != len(rows) or expected != index.keys():
        raise ValueError('Incomplete or duplicate pairs')
    return index


def check_prior(index):
    matched = set()
    with PRIOR.open(encoding='utf8', newline='') as f:
        for row in csv.DictReader(f):
            if row['mix'] != 'Mix_NdxHeavy':
                continue
            tier = row['tier']
            key = (tier, row['profile'], row['limit'], row['window'],
                   int(row['sample_id']), baseline(tier), row['case'])
            if key in index:
                for field in ('annual_twr', 'max_drawdown', 'final_cny', 'unpaid_cny',
                              'queue_completion_days'):
                    if row[field] and float(row[field]) != index[key][field]:
                        raise ValueError((key, field))
                matched.add(key)
    if matched != {k for k in index if k[-2] == baseline(k[0])}:
        raise ValueError('Missing prior reference')
    return len(matched)


def score(index, tier, profile, limit, variant):
    def get(w, i, case='base', arm=variant):
        return index[tier, profile, limit, w, i, arm, case]

    pairs = [(get(w, i), get(w, i, arm=baseline(tier))) for w, i in product(r.CORE, r.IDS)]
    joint = {w: [get(w, i, 'joint')['max_drawdown'] - get(w, i)['max_drawdown']
                 for i in r.IDS] for w in r.LOCAL}
    med = {w: median(values) for w, values in joint.items()}
    queue = [a['queue_completion_days'] for a, _ in pairs if a['queue_completion_days'] is not None]
    result = dict(tier=tier, profile=profile, limit=limit, variant=variant,
                  joint_dd=med, passes=max(med.values()) <= r.THRESHOLD,
                  worst_joint_dd=max(map(max, joint.values())),
                  cleared=len(queue), queue_completion_days=mean(queue) if queue else None,
                  min_cash_ratio=mean(a['min_cash_ratio'] for a, _ in pairs),
                  worst_cash_ratio=min(a['min_cash_ratio'] for a, _ in pairs),
                  depletion_fraction=mean(a['depleted_sessions']/a['sessions'] for a, _ in pairs),
                  wins=sum(a['annual_twr'] > b['annual_twr'] for a, b in pairs))
    for field in ('annual_twr', 'max_drawdown'):
        result[field] = mean(a[field] for a, _ in pairs)
        result['delta_'+field] = mean(a[field]-b[field] for a, b in pairs)
    return result


def analyze(rows):
    index = validate(rows)
    matched = check_prior(index)
    scores = [score(index, tier, profile, limit, variant)
              for tier, profiles in r.ARMS.items() for profile, limit in product(profiles, r.LIMITS)
              for variant, _, _ in r.designs(tier)]
    gaps = {}
    for row in rows:
        if row['case'] == 'S2':
            gap = {k: row[k] for k in ('unpaid_cny', 'due_cny', 'gap')}
            if gaps.setdefault(row['reserve_months'], gap) != gap:
                raise ValueError('Inconsistent S2')
    return dict(prior_matches=matched, simulations=len(rows), gaps=gaps, scores=scores)


def factors(scores, tier):
    designs = {v: p for v, _, p in r.designs(tier) if v.startswith('S')}
    by_key = {(a['profile'], a['limit'], a['variant']): a for a in scores if a['tier'] == tier}
    for field in next(iter(designs.values())):
        levels = sorted({p[field] for p in designs.values()}, key=abs)
        for level in levels[1:]:
            pairs = []
            for v, p in designs.items():
                if p[field] != level:
                    continue
                ref = next(k for k, q in designs.items() if q == {**p, field: levels[0]})
                for profile, limit in product(r.ARMS[tier], r.LIMITS):
                    pairs.append((by_key[profile, limit, v], by_key[profile, limit, ref]))
            yield field, levels[0], level, pairs


def report(metrics):
    scores = metrics['scores']
    lines = ['# Round 3.6 ｜ 储备缺口与战术现金', '',
             f"共 {metrics['simulations']:,} 条模拟，逐项复核第 3.5 轮 {metrics['prior_matches']} 条重合基线。",
             'NdxHeavy 为标普、纳指、境内 30/40/30。三组独立日额度均按标普/纳指排序。'
             'Mode A 不卖出。S2 与联合冲击分别施加在 R2、R3，收益和回撤取无冲击路径。', '',
             '## S2 现金缺口', '',
             '2022 年 1–6 月断收，每月支出 5,000 元，3 月首交易日另付 10,000 元。'
             '头两个月为现金，其余短债折价 2%。各权益、样本、额度和杠铃的同月数缺口一致。', '',
             '|储备月数|未付元|占 40,000 元|', '|---:|---:|---:|']
    for months, g in sorted(metrics['gaps'].items()):
        lines.append(f"|{months}|{g['unpaid_cny']:,.2f}|{g['gap']:.2%}|")
    lines += ['', '零缺口需要 2 + 6 / 0.98 ≈ 8.1224 个月，整月最低 9 个月。'
              '4–6 个月均超过 10% 缺口。若允许 5%–10% 缺口，按同一公式反推需约 7.31–7.71 个月，'
              '该区间没有整数月。缺口只衡量储备支付能力，未假设变卖投资补足。', '',
              '## 配对方法', '',
              f'沿用 3.4 的 Halton 序号 {list(r.IDS)}。每个杠铃和额度下，W1/W2/W3/R2/R3 与样本等权，'
              '先按同一窗口与序号相减，再平均。基线为本档原战术、6 月储备和 50% 或 70% 权益。'
              'E 表示权益百分比，M 表示月数，黄金固定 10%，各大类下限为目标减 5 个百分点。'
              '战术网格固定基线权益与储备，S/F/A/C/D 分别为分流%、现金底线%、alpha%、冷却自然日和触发跌幅绝对值%。'
              '未覆盖战术与其他目标、储备的交互。', '',
              '联合压力为利率 +150bp、利差 +100bp。R2 和 R3 各自的配对 MaxDD 增量中位数均 ≤1pp 才通过。'
              '这不限制绝对回撤。以下 Δ 单位为百分点，回撤为正值，增大表示恶化。'
              '窗口重叠且只抽取部分样本，收益差为历史描述，不能证明未来增益。']
    for tier, profiles in r.ARMS.items():
        subset = [a for a in scores if a['tier'] == tier]
        tactical = [a for a in subset if a['variant'].startswith('S')]
        passed = [a for a in tactical if a['passes']]
        lines += ['', '## '+tier, '', '### 储备与权益', '',
                  '|方案|年化 TWR|ΔTWR|MaxDD|ΔMaxDD|通过 / 6|未通过的杠铃与额度|',
                  '|---|---:|---:|---:|---:|---:|---|']
        for v, _, _ in r.designs(tier):
            if v.startswith('S'):
                continue
            group = [a for a in subset if a['variant'] == v]
            failed = [a['profile']+' '+a['limit'] for a in group if not a['passes']]
            lines.append(f"|{v}|{mean(a['annual_twr'] for a in group):.3%}|"
                         f"{100*mean(a['delta_annual_twr'] for a in group):+.4f}|"
                         f"{mean(a['max_drawdown'] for a in group):.3%}|"
                         f"{100*mean(a['delta_max_drawdown'] for a in group):+.4f}|"
                         f"{len(group)-len(failed)}|{', '.join(failed) or '—'}|")
        if tier == 'Balanced':
            lines += ['', '延长储备可以降低平均最大回撤，但会降低年化收益。仅改变储备无法让所有额度与杠铃通过。'
                      '现金底线限制下单时的支出，持仓上涨仍可令现金占比跌破底线。'
                      '因此即使提高底线，也不能保证战术现金永不耗尽。']
        else:
            lines += ['', '保留 6 个月储备时，提高权益的平均收益增量超过单独缩减储备两个月，同时带来更大的绝对回撤。'
                      '权益占比上升也会降低债券权重，联合冲击通过不能解释为组合更安全。'
                      '战术网格中，提高 alpha 的平均收益增量较小，加大分流或等待更深跌幅均降低平均收益。']
        lines += ['', '### 战术参数的独立影响', '',
                  f"共 {len(tactical)} 个方案与杠铃、额度组合，{len(passed)} 个通过，"
                  f"其中 {sum(a['delta_annual_twr'] > 0 for a in passed)} 个年化超过原战术。"
                  '下表每次仅改一个参数，其余固定在相同网格点。均值包含失败组，末列统计改动后通过且比改动前年化更高的对数。', '',
                  '|参数变化|ΔTWR|ΔMaxDD|Δ最低现金占比|通过且增收 / 配对|',
                  '|---|---:|---:|---:|---:|']
        for field, low, high, pairs in factors(scores, tier):
            changes = [mean(a[k]-b[k] for a, b in pairs)*100
                       for k in ('annual_twr', 'max_drawdown', 'min_cash_ratio')]
            wins = sum(a['passes'] and a['annual_twr'] > b['annual_twr'] for a, b in pairs)
            lines.append(f'|{field} {low} → {high}|' + ''.join(f'{x:+.4f}|' for x in changes)
                         + f'{wins}/{len(pairs)}|')
        lines += ['', '### 分额度结果', '',
                  '列出原战术、通过组中年化最高与最低、平均最低现金占比最高以及未通过组中年化最高的方案。'
                  '最低现金占比取每日收盘现金除以战术总市值的路径最小值，再跨路径平均。'
                  '低现金日为现金低于初始战术拨款 10% 的交易日占比。队列为初始美股订单清空的平均交易日数。', '',
                  '|杠铃|额度|类别|方案|ΔTWR|ΔMaxDD|R2 增量|R3 增量|最低现金占比|低现金日|队列|',
                  '|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|']
        for profile, limit in product(profiles, r.LIMITS):
            group = [a for a in subset if a['profile'] == profile and a['limit'] == limit]
            eligible = [a for a in group if a['variant'].startswith('S') and a['passes']]
            failed = [a for a in group if a['variant'].startswith('S') and not a['passes']]
            picks = [('基线' + ('通过' if group[0]['passes'] else '失败'), group[0])]
            if eligible:
                picks.extend([('高收益', max(eligible, key=lambda a: a['annual_twr'])),
                              ('低收益', min(eligible, key=lambda a: a['annual_twr'])),
                              ('留现金', max(eligible, key=lambda a: a['min_cash_ratio']))])
            if failed:
                picks.append(('失败', max(failed, key=lambda a: a['annual_twr'])))
            for label, a in picks:
                queue = a['queue_completion_days']
                days = f'{queue:.1f}' if queue is not None else '未清'
                lines.append(f"|{profile}|{limit}|{label}|{a['variant']}|"
                             f"{100*a['delta_annual_twr']:+.4f}|{100*a['delta_max_drawdown']:+.4f}|"
                             + ''.join(f'{100*x:+.4f}|' for x in a['joint_dd'].values())
                             + f"{a['min_cash_ratio']:.2%}|{a['depletion_fraction']:.2%}|{days}|")
    lines += ['', '[配置](config.json) · [全部方案与最差单样本冲击](metrics.json) · [逐路径结果](raw.csv)', '']
    return '\n'.join(lines)


def save(data, output):
    if data['sha256'] != r.fingerprints():
        raise RuntimeError('Simulation inputs changed')
    metrics = analyze(data['rows'])
    name = datetime.now().strftime('%Y%m%d-%H%M%S-round3_6-bullets-and-gap')
    dest = r.ROOT/'runs'/name
    folder = output/name
    config = dict(run=name, mode='A', seed=SEED, bases=BASES, sample_ids=r.IDS,
                  windows=r.CORE, stress_windows=r.LOCAL, profiles=r.PROFILES, arms=r.ARMS,
                  equity_weights=r.MIX, bucket_limits=r.LIMITS,
                  scenarios={k: asdict(r.settings_for(k)) for k in r.LIMITS},
                  templates={t: {i: asdict(r.samples(t)[i]) for i in r.IDS} for t in r.ARMS},
                  overrides={t: {v: dict(reserve_months=m, **p) for v, m, p in r.designs(t)}
                             for t in r.ARMS},
                  turnover_cost=COST, shock_date=str(SHOCK), rate_spread=JOINT,
                  rate_duration=RATE, spread_duration=SPREAD, max_paired_dd_increment=r.THRESHOLD,
                  income_stop=r.STOP, emergency_month=r.STOP[2], emergency_cny=r.EMERGENCY,
                  short_haircut=r.HAIRCUT, prior=str(PRIOR.relative_to(r.ROOT)),
                  sha256={**data['sha256'], 'prior_raw': r.digest(PRIOR),
                          'round3_6_report.py': r.digest(Path(__file__))})
    body = report(metrics)
    folder.mkdir()
    for filename, obj in [('config.json', config), ('metrics.json', metrics)]:
        (folder/filename).write_text(json.dumps(obj, allow_nan=False, indent=2)+'\n', encoding='utf8')
    with (folder/'raw.csv').open('x', encoding='utf8', newline='') as f:
        writer = csv.DictWriter(f, [*data['rows'][0], 'unpaid_cny', 'due_cny', 'gap'])
        writer.writeheader()
        writer.writerows(data['rows'])
    (folder/'report.md').write_text(body, encoding='utf8')
    manifest = ''.join(f'{r.digest(p)}  {p.name}\n' for p in sorted(folder.iterdir()))
    (folder/'SHA256SUMS').write_text(manifest, encoding='utf8')
    if dest != folder:
        dest.mkdir()
        for path in folder.iterdir():
            os.link(path, dest/path.name)
    passed = sum(a['passes'] for a in metrics['scores'])
    with (r.ROOT/'INDEX.md').open('a', encoding='utf8') as f:
        f.write(f"|Round 3.6 战术现金与储备缺口|[{name}](runs/{name}/report.md)|"
                f"{metrics['simulations']} 条模拟，{len(r.IDS)} 个配对样本|"
                f"联合压力通过 {passed}/{len(metrics['scores'])}，S2 零缺口最低 9 个月|\n")
    print(folder)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    save(r.compute(), args.output)
