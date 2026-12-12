"""Render paired summaries without re-running the daily accounting."""
from interval_runner import triple


def positive(groups,side):
    hits = sum(g['summary'][side]['final_cny']['P50']>0 for g in groups)
    return f'{side} {hits}/{len(groups)}'


def table(lines,groups,extra=False):
    header = '|档位|窗口及实际日期|日限额|策略或配对差|期末净资产（元）|TWR 年化 %|最大回撤 %|最长水下／恢复日数|战术耗尽交易日|'
    if extra:
        header += '未付（元）|折价损失（元）|储备不足交易日|'
    lines.extend(['',header,'|'+'---|'*(header.count('|')-1)])
    for g in groups:
        label = g['window'].split('_')[0]
        if 'short' in g:
            label += f" 短 {g['short']:.0%}，余下中端 {g['med_fraction']:.0%}"
        prefix = f"|{g['tier']}|{label} · {g['start']} 至 {g['end']}|{g['limit']}|"
        for key,q in g['summary'].items():
            cells = [triple(q['final_cny']),triple(q['annual_twr'],100,2),
                     triple(q['max_drawdown'],100,2),triple(q['max_underwater_days'],1,1),
                     triple(q['depleted_sessions'],1,1)]
            if extra:
                cells.extend(triple(q[k]) for k in ('unpaid_cny','haircut_cny','survival_breach_days'))
            lines.append(prefix+key+'|'+'|'.join(cells)+'|')
    lines.append('')


def walk(lines,tests):
    lines.extend(['## E2 · 五年训练、两年样本外检验','',
        '2002 年起逐年推进，使用长周期人民币序列。各档按训练期 Pure100 年化 TWR 减最大回撤取最高分，同分取最小编号。'
        '两模式沿用同一入选参数，测试期从初始资金独立起算。另列全部参数的样本外中位数。相邻测试窗重叠一年，首尾年份受本地数据覆盖限制。','',
        '从保守到平衡再到进取，年化收益和最大回撤分别检验非递减。两者同时成立才计入联合通过。','',
        '|方法|模式|收益有序|回撤有序|联合通过|','|---|---|---:|---:|---:|'])
    for method in ('selected','median'):
        for mode in ('Pure100','A'):
            rows = [t for t in tests if t['method']==method and t['mode']==mode]
            counts = [f"{sum(t[k] for t in rows)}/{len(rows)}" for k in ('return_order','risk_order','joint')]
            lines.append(f'|{method}|{mode}|'+'|'.join(counts)+'|')
    lines.extend(['','下表每组三值依次为保守、平衡、进取。selected 为训练选样，median 为全样本中位数。','',
                  '|测试期|方法|模式|年化 TWR %|最大回撤 %|联合通过|','|---|---|---|---|---|---|'])
    for t in tests:
        values = [' / '.join(f'{v*100:.2f}' for v in t[k]) for k in ('returns','risks')]
        lines.append(f"|{t['start']} 至 {t['end']}|{t['method']}|{t['mode']}|"+'|'.join(values)+
                     ('|是|' if t['joint'] else '|否|'))


def report(index,metrics):
    groups = metrics['groups']
    def part(code):
        return [g for g in groups if g['part']==code]
    if not index:
        title = 'Round 3.1 三档校准与高点入场'
        size = '核心 30 × 3 × 36，高点 12 × 2 × 36'
        summary = '，'.join([positive(part('A'),k) for k in ('A-Pure100','B-Pure100','B-A')]
                            + [positive(part('B'),'P1-P0')])
    else:
        title = 'Round 3.2 杠铃、汇率、生存与滚动验证'
        size = '压力 30 组，滚动 19 窗 × 3 档，每组 36 样本'
        summary = '，'.join([positive(part('C'),'joint-base'),positive(part('Proxy'),'dividend_lv-dividend'),
                            positive(part('WF'),'A-Pure100')+'（滚动全样本）'])
    lines = ['# '+title,'',size+'。期末净资产配对差中位数为正的组数为 '+summary+'。','',
        '## 口径','',
        '每档 36 组固定种子分层样本。储蓄与短端的抽样设计为 3 × 3 等频交叉，本轮统一固定为每月净结余 2,500 元、短端 50%，仅 C 改动短端。'
        '初始 50 万元，月支出 5,000 元，预留 6 个月，前两个月为现金。Q1 排队年化 2%，A_LowFee 申购 0.12%，美股 QDII 年费拖累 0.65%。'
        '默认杠铃每日按短中长 50/25/25 混合，骑乘加成为零。','',
        '保守、平衡、进取的权益区间分别为 20–30%、45–55%、65–75%，债券为 60–70%、35–45%、15–25%，黄金均为 5–15%。'
        '新增权益按美股宽基、科技、境内 45/20/35 分配。Pure100 不分流，A 战术只买，B 按样本止盈并回流。','',
        '分位表按 P10 / P50 / P90 排列，先按编号相减再线性插值。收益与回撤差为百分点，回撤以正数表示损失。'
        '恢复沿用 Round 2.6 最长水下自然日，未恢复按末日截尾，逐路径标记 underwater_at_end。战术耗尽为现金低于初始战术额 10% 的累计交易日，纯战略记零。','',
        'W 与 Peak1 使用人民币折算长序列，上证代理境内权益，短端面值，中端由现金和 IEF 各半合成。其余使用境内 ETF，长端取此前最近共同交易日的人民币 IEF。'
        '本地代理价格未另核验复权。分位反映参数敏感性，窗口重叠，不能解释为独立概率。','']
    if not index:
        lines += ['## A · 三档核心矩阵']
        table(lines,part('A'))
        lines += ['## B · 高点入场','',
                  '均用模式 A。P0 首日提交全部战略订单，P1 将初始战略股票分 12 个月释放，回撤进入阈值额外释放一期。'
                  '待分期资金在 Peak1 按年化 2% 计息，另两窗跟踪现金 ETF。']
        table(lines,part('B'))
    else:
        lines += ['除滚动对照外均采用 A，日限额 1,000 元。冲击自 2022-01-04 起生效，均为一次性价格变动。','',
                  '## C · 保守档季度再平衡','',
                  '每季首个交易日收盘按目标复位，单边换手额（绝对偏差之和的一半）收取 0.05%。'
                  '中长端假设修正久期 5 和 8 年，按久期线性估损。rate 为利率 +150bp，spread 为利差 +100bp，joint 同时施加。'
                  '同组 base 同样计费。利差为合成压力，未模拟凸性或信用迁移。']
        table(lines,part('C'))
        lines += ['## D1 · 境内代理共同交易日']
        table(lines,part('Proxy'))
        lines += ['## D2 · 汇率冲击','',
                  'USD±15% 表示美元兑人民币上移或下移 15%，只调整两只美股 ETF 与长端 IEF。境内黄金未另加汇率冲击。']
        table(lines,part('FX'))
        lines += ['## E1 · 生存储备折价','',
                  '2022 年 1–6 月失业，第三月追加 10,000 元应急支出。现金先用，储备短债按面值的 98% 到账，未付不结转。'
                  '六个月与八个月储备均存在支付缺口，未付金额不从投资仓扣除，期末净资产差不能单独衡量保障效果。']
        table(lines,part('S2'),True)
        walk(lines,metrics['monotonicity'])
        lines += ['','## E3 · 测试窗全样本配对分位']
        table(lines,part('WF'))
    lines += ['','复现命令为 `python docs/research/backtests/engine/round3.py`。配置、输入哈希及逐样本结果见同目录 JSON。','']
    return '\n'.join(lines),title,size,summary
