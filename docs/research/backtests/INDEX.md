# 回测索引

|轮次|快照|配对样本|期末差额中位数为正的组合|
|---|---|---:|---:|
|Round 1 区间与摩擦|[20261212-101543-round1-interval-friction](runs/20261212-101543-round1-interval-friction/report.md)|5 × 3 × 36|4/15|
|Round 2 平衡杠铃（B−A）|[20261212-102618-round2-balanced-barbell](runs/20261212-102618-round2-balanced-barbell/report.md)|6 × 2 × 2 × 36|2/24|
|Round 2.5 平衡档诊断（A−纯战略）|[20261212-103541-round2_5-balanced-diagnostics](runs/20261212-103541-round2_5-balanced-diagnostics/report.md)|5 × 2 × 36，另含队列、冲击、延迟对照|4/10|
|Round 2.6 高点入场压力测试（平衡档）|[20261212-104123-round2_6-peak-entry](runs/20261212-104123-round2_6-peak-entry/report.md)|3 × 2 × 36，每组 3 种入场策略|P1−P0 4/6，P2−P0 3/6|
|Round 2.7 美股 QDII 费用与公司数量（平衡档）|[20261212-105614-round2_7-qdii-cost-providers](runs/20261212-105614-round2_7-qdii-cost-providers/report.md)|2 × (2 × 4 + 7) × 36，低费 A/C 平衡点 4.8028 个月|A 相对 A_LowFee 0/12，B 相对 Ref_1000 0/12|
|Round 3.1 三档校准与高点入场|[20261212-111313-round3_1-three-tiers-matrix](runs/20261212-111313-round3_1-three-tiers-matrix/report.md)|核心 30 × 3 × 36，高点 12 × 2 × 36|A-Pure100 16/30，B-Pure100 2/30，B-A 2/30，P1-P0 8/12|
|Round 3.2 杠铃、汇率、生存与滚动验证|[20261212-111313-round3_2-stress-barbell-wf](runs/20261212-111313-round3_2-stress-barbell-wf/report.md)|压力 30 组，滚动 19 窗 × 3 档，每组 36 样本|joint-base 0/18，dividend_lv-dividend 3/3，A-Pure100 14/57（滚动全样本）|
|Round 3.3 权益子桶与久期|[20261212-171944-round3_3-subbuckets-duration](runs/20261212-171944-round3_3-subbuckets-duration/report.md)|权益 108 组，联合压力 18 组，危机 3 组，各 36 样本|2008 年杠铃相对现金收益改善 9/9，回撤改善 0/9|
|Round 3.4 联合校准与压力测试|[20261212-174439-round3_4-joint-stress](runs/20261212-174439-round3_4-joint-stress/report.md)|基准 450 组，压力 540 组，各 36 样本|联合−3.3 9/45，联合−生产 5/45|
|Round 3.5 非对称 QDII 日额度|[20261212-181047-round3_5-asymmetric-qdii-caps](runs/20261212-181047-round3_5-asymmetric-qdii-caps/report.md)|基准 720 组，压力 864 组，各 36 样本|联合压力通过 84/135，生产 9/9|
|Round 3.6 战术现金与储备缺口|[20261212-181854-round3_6-bullets-and-gap](runs/20261212-181854-round3_6-bullets-and-gap/report.md)|28350 条模拟，7 个配对样本|联合压力通过 474/558，S2 零缺口最低 9 个月|
|Round 3.7 纯战略区间与美股上限|[20261212-184551-round3_7-strategic-ranges-us-cap](runs/20261212-184551-round3_7-strategic-ranges-us-cap/report.md)|43560 条路径，四组配对|联合压力通过 231/330，进取档 8 个月仍缺 1.50%|
|Round 3.8 久期与越界容忍度|[20261212-224749-round3_8-duration-ytm-tolerance](runs/20261212-224749-round3_8-duration-ytm-tolerance/report.md)|99 条路径，三档逐日回放|久期代理与分阶段容忍度，YTM 仅固定截面试算|
