"""Append a new Round 3.8 snapshot and verify the project copy."""
import argparse
import csv
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from shutil import copyfile

import round3_8 as a
from round3_8 import r


def numbers(values, digits=2):
    return ' / '.join(f'{x:.{digits}f}' for x in values)


def report(metrics):
    lines = [
        '# Round 3.8 · 久期、基准与越界容忍度', '',
        '三档各 15 条基准路径，加 R2、R3 的联合冲击、汇率冲击、断供各 6 条。'
        '每个路径交易日等权，重叠窗口和重复情景不代表独立样本。raw.csv 每行一条路径，'
        'metrics.json 的 base_stats 单列基准样本。分位数按排序后 (n−1)p 线性插值。', '',
        '沿用 3.7 的 95% 增量战略投入和 5% 停泊，独立日限额 100/300、100/500、300/1000。'
        '仅在美股超过权益 75% 时换仓，债券指数季初再平衡。按收盘成交市值核算，'
        '战略分母剔除应急金、停泊及未成交队列，权益内部只分摊已成交权益。'
        'ndx100 对应 PAM 的 nasdaq100。', '',
        '## 口径与适用范围', '',
        '- 久期为模型估计。沿用 3.3 的 0.5 / 4 / 7.5 年修正久期代理，按各季首日重置后的价格比漂移。'
        '总债仓另加实际剩余应急短债，含 S2 提取与回补，排除两个月现金。'
        '目标取总债仓中位数，绿区取 P10–P90，向外取整至 0.01 年，黄区延至 P1–P99。',
        '- 五条曲线取仓库中 2026-11-02 同日公开样本，按清单校验。保留 v4 曲线配置以隔离期限效应。'
        '对加权利率 y，短票用 t/(1+ty)，整年平价年付息债用 [1−(1+y)^−t]/y。'
        '每个战略分仓在相邻久期节点线性配重，再按哑铃合并。应急金随时间变化，不加入固定基准。',
        '- **缺少逐日持仓现金流、YTM 和同期曲线。** W 窗口含现金与 IEF 代理，R 窗口也含境外债。'
        '以下仅用固定截面重估漂移权重，不能还原历史 YTM。以全仓国债映射为中心情景，'
        '另逐一替换为其余曲线，利差为含储备组合映射收益率减固定基准。'
        '下侧取每日五情景最小利差的 P1，上侧取最大利差的 P99，向外取整至 bp，至少 1 bp。'
        '仅作敏感性试算，需同期真实数据复核。',
        '- 越界量为超出目标 ±5 pp 的额外距离，未越界记零。每侧按 P99 向上取整至 0.5 pp，最低 0.5 pp。'
        '区间内 GREEN，额外距离不超过容忍度为 YELLOW，再超出为 RED。'
        '建仓期用全期值，首次申购队列清完次日起建议切换至稳态值，避免长期放宽结构性偏离。'
        '仅能配置一套时，全期值优先减少建仓误报，但会降低灵敏度。红灯率为样本内任一配置项越界日占比，'
        '未标注真实异常，不能据此推断误报率。', '',
        '参数见 metrics.json 的 parameters，比例用小数，年限用年。after_initial_queue 为稳态复算，'
        '仅建议切换其中的配置和权益容忍度。', '']
    for design in a.DESIGNS:
        tier, e, mix, profile, months = design
        info = metrics[tier]
        mature = info['after_initial_queue']
        b, p, s = info['benchmark'], info['parameters'], info['stats']
        lines += [f'## {tier} · {e}/{90-e}/10 · {"/".join(map(str, mix))} · {profile} · {months} 个月', '',
                  f"全期 {info['days']} 日，任一配置红灯 {info['any_drift_red']:.2%}。"
                  f"稳态 {mature['days']} 日，按稳态阈值红灯 {mature['any_drift_red']:.2%}。", '',
                  '|指标|min|P10|P50|P90|max|', '|---|---:|---:|---:|---:|---:|']
        for key, label in [('duration', '总债仓（年）'), ('strategic_duration', '战略债仓（年）'),
                           ('spread_bp', '国债映射利差（bp）')]:
            lines.append(f'|{label}|'+''.join(f'{s[key][k]:.4f}|' for k in ('min','P10','P50','P90','max')))
        tol = [p[f'bond.ytm.{side}_tolerance'] for side in a.SIDES]
        lines += ['', '久期目标、下限、上限、下容忍、上容忍（年）为 '+
                  numbers([p['bond.duration.'+k] for k in ('target','lower','upper','lower_tolerance','upper_tolerance')], 4),
                  '', '期限 3m / 6m / 1y / 2y / 3y / 5y / 7y / 10y 权重（%）为 '+
                  numbers([100*x for x in b['tenor'].values()], 4),
                  '', '国债 / 国开 / 农发 / 进出口 / 地方政府 AAA 权重（%）为 '+
                  numbers([100*x for x in b['curve'].values()], 0)+'。各曲线独立套用上述期限的收益率（%）为 '+
                  numbers([100*x for x in b['by_curve'].values()], 4),
                  '', f"基准久期 {b['duration_years']:.6f} 年，战略目标 {b['target_years']:.3f} 年，"
                  f"基准收益率 {b['ytm']:.4%}。试算下 / 上容忍 {numbers([10000*x for x in tol],0)} bp"
                  f"（{numbers([100*x for x in tol])} pp）。", '',
                  '|超界方向（pp）|P50|P90|P95|max|全期容忍|稳态容忍|',
                  '|---|---:|---:|---:|---:|---:|---:|']
        for key in a.DRIFTS:
            field = key+'_tolerance'
            lines.append(f'|{key}|'+''.join(f'{s[key][k]:.2f}|' for k in ('P50','P90','P95','max'))+
                         f"{100*p[field]:.1f}|{100*mature['parameters'][field]:.1f}|")
        lines.append('')
    return '\n'.join(lines+['[配置](config.json) · [统计](metrics.json) · [逐路径](raw.csv)', ''])


def save(data, output):
    if data['sha256'] != a.fingerprints():
        raise RuntimeError('Inputs changed before publication')
    name = datetime.now().strftime('%Y%m%d-%H%M%S-round3_8-duration-ytm-tolerance')
    folder, dest = output/name, r.ROOT/'runs'/name
    config = dict(run=name, sha256=data['sha256'], designs=a.DESIGNS, profiles=r.PROFILES,
                  windows=r.CORE, stress_windows=r.LOCAL, cases=['base','joint','fx','S2'],
                  settings={k: asdict(r.settings_for(k)) for k in r.LIMITS},
                  reserve_override='last field of each design', us_cap=r.CAP, parked=r.PARK,
                  parked_rate=r.YIELD, rate_duration=a.RATE, spread_duration=a.SPREAD,
                  shock_date=str(a.SHOCK), joint=a.JOINT, fx=-.15, income_stop=r.STOP,
                  short_haircut=r.HAIRCUT, emergency_extra=r.EXTRA, curve_date=a.DATE,
                  ytm_model='static curve scenarios only', realized_ytm_available=False,
                  band_pp=5, tolerance_percentile=99, tolerance_step_pp=.5)
    folder.mkdir()
    for filename, obj in [('config.json', config), ('metrics.json', data['metrics'])]:
        (folder/filename).write_text(json.dumps(obj, allow_nan=False, indent=2)+'\n', encoding='utf8')
    with (folder/'raw.csv').open('x', encoding='utf8', newline='') as f:
        writer = csv.DictWriter(f, list(data['rows'][0]))
        writer.writeheader()
        writer.writerows(data['rows'])
    (folder/'report.md').write_text(report(data['metrics']), encoding='utf8')
    manifest = ''.join(f'{r.digest(p)}  {p.name}\n' for p in sorted(folder.iterdir()))
    (folder/'SHA256SUMS').write_text(manifest, encoding='utf8')
    if dest.resolve() != folder.resolve():
        dest.mkdir()
        for path in folder.iterdir():
            copyfile(path, dest/path.name)
            if r.digest(path) != r.digest(dest/path.name):
                raise RuntimeError('Copy mismatch')
    with (r.ROOT/'INDEX.md').open('a', encoding='utf8') as f:
        f.write(f'|Round 3.8 久期与越界容忍度|[{name}](runs/{name}/report.md)|'
                f"{len(data['rows'])} 条路径，三档逐日回放|久期代理与分阶段容忍度，YTM 仅固定截面试算|\n")
    print(folder)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    save(a.compute(), parser.parse_args().output)
