# SOURCE-02 固定快照关系映射与条款评估（wave6）

本轮是 `MANUAL_GIT_GOVERNANCE` 下的新增证据投影，authoring base `9556d92453e330ed4cf5832e73fbf70f4bd8b587`。**SOURCE-02 仍 NOT_PASS；实际目标基金总数、完整所需份额总数均 UNKNOWN。** 未改变 accepted manifest、旧评估、冻结正文、归档 `.gpt-codex`、后端、scheduler 或 cleanup。此文档不是独立审查或生产准入。

## 固定范围与可复查结果

固定中国证监会《公募基金产品索引（截至20260630）》；版本日期 2026-06-30，官方 issue 2026-07-19，网页 PubDate 2026-08-22 19:47:19，三者保持分开。复用完整 XLSX 原始 SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`，1,062,379 bytes，`Sheet1!A1:D14172`，14,170 唯一主码。本轮只在该固定集合中发现和映射，不要求证明快照之后永远无新增。

| 可核对量 | 数量及含义 |
| --- | --- |
| 宽名称离线扫描 | 885；QDII、海外、美国、全球、美元及指数名称变体等 |
| 收窄海外/指数变体队列 | 306；去除“兴证全球”品牌造成的全球字样噪声 |
| 输出候选发现队列 | 307；306 加官方材料发现的隐名混合 benchmark 007896 |
| 既有明确名称候选 | 40；含 096001 等权 benchmark mismatch，不能当作完整目标宇宙 |
| 已覆盖监管主码 | 35；82 份额按同一基金身份归并，不能把旧 candidate_code 的 53 个值当作 53 只基金 |
| 已评估精确份额 | 82；继承 v10，未刷新其当前状态 |
| 独立 missing vectors | 5：007721、018043、513110、019524、019736；由并行 facts lane 处理 |
| 管理人品牌关联 | 18；只是发现/分组标识，不等同逐主码法律所有者证明 |
| 已有 reviewed 或原件重读的精确管理人名称 | 18 个不同名称，填充 25 个主码；其余保留 UNKNOWN 与品牌线索 |
| ETF→联接候选边 | 13；2 有既有明确目标代码，8 有既有目标名称并等待代码连接核验，3 尚缺精确目标名称/代码绑定 |
| 本快照实际目标基金/所需份额总数 | UNKNOWN / UNKNOWN |

逐监管行→身份→relation→份额向量→manager→classification 见[主码映射](SOURCE02-wave6-mapping-snapshot-20261014.csv)；逐份额见[82 行投影](SOURCE02-wave6-mapping-shares-20261014.csv)；[反向联接表](SOURCE02-wave6-mapping-reverse-feeders-20261014.csv)保留候选与已证明代码关系的区别；[发现队列](SOURCE02-wave6-mapping-candidates-20261014.csv)保留全部 307 条的行号、原因与处理状态。[机器证据](SOURCE02-wave6-mapping-evidence-20261014.json)包含来源/hash、分组规则、主码对象与未闭合假设。

82 行分类仍为：`CURRENTLY_AVAILABLE/OFFICIAL_CURRENT_POSITIVE` 22、`NO_CURRENT_RESTRICTION_PUBLISHED` 0、临时排除 22、INELIGIBLE 18、UNRESOLVED 20。这些数字只描述既有已评估精确份额，不是当前全部 target universe。本轮不把统一 assessment cutoff 当作 82 次当前官网检查。

## 关系证据的具体限度

反向候选表将目标 ETF 与已有 feeder 主码放在同一固定快照上。明确代码边是广发 `270042 → 159941`（既有 000055/006480 份额证据）及招商 `019547 → 159659`。大成、华夏两组、华安、易方达、汇添富已有目标名称证据；本轮进一步重读已受审博时 DOCX 原件，016055 原件 `f514d7…` 的 `word/document.xml` body paragraph 157 和 050025 原件 `cb2d52…` 的 paragraph 109 分别明确博时纳斯达克100 ETF 与博时标普500 ETF 名称。其代码连接仍作为可审查 candidate join，没有借同名或同管理人自动制造新代码证明。嘉实 016532、国泰 017028、华泰柏瑞 019524 的精确目标名称/代码绑定仍未由此投影闭合。

普通指数基金不能因为同管理人有相同指数 ETF 就改成 ETF feeder；基金经理兼任、目标 ETF 法律文件允许将来发行联接、季度持仓出现目标 ETF，也都不能证明实际完整的反向联接集合。官网检索未命中不证明“没有 feeder”。候选表中的非目标名称行没有被名称规则法律排除。

现有份额并集也不能独立证明 sibling completeness。新增份额、更名及原有隐名关系需要官方身份/法律材料；已有身份、class、currency、historical manager-direct 事实保持有效，不因其不是最新法律文件而抹除。未取得全快照适用的完整关系集合，因此仍有有限的隐名/更名发现缺口；不以 14,170 份法律文档扫描作为补救条件。

## 新的隐名混合 benchmark 边界

007896 在固定快照中是易方达优选多资产三个月持有混合（FOF），其[官方产品页](https://www.efunds.com.cn/Mobile/fund/007896.shtml)记录自 2026-06-01 起采用中证800 35%、S&P500 30%、中债 25%、黄金 10% 的混合比较基准，并以多资产配置、基金优选实现长期稳健增值。新原件 329,864 bytes、SHA256 `4105202d437b4f60de6a04a84452e3cf1631edfcfa9fba2c7a16f08bdca38c49`，2026-10-14T12:00:43.580406Z 取得，静态“基本信息/业绩比较基准”可核对。

标记为 `TARGET_RELATION_NOT_EXCLUSIVE_MIXED_BENCHMARK` / `UNQUALIFIED_TARGET_RELATION`。它持有目标 ETF 的事实不升级成 feeder；也不据 30% comparator 自动认定为 S&P500 跟踪基金。现有 EQ-003 的资金桶要求目标指数/feeder 关系，此候选尚未建立该资格证明，应继续以官方投资目标与法律关系判别适用性。冻结规则未逐一列出混合 comparator 的例子，不自动意味着必须修改基线或请求用户扩大池。本轮没有作最终 INELIGIBLE，也没有制造其完整 share vector、申购资格或 current classification。它只加入发现附表，不混入上述 82 行计数。

## 实际角色与四种动作的条款状态

[动作矩阵](SOURCE02-wave6-mapping-terms-20261014.csv)按实际角色分开 discovery、normalized manifest facts、retained raw、periodic refresh；[条款机器记录](SOURCE02-wave6-mapping-terms-20261014.json)记录六份原件及精确物理行。证监会、富国、摩根复用受审原始 bytes，并从 UTF-8 原件重新投影中文条款，不复用旧 metadata 的乱码 quote。华夏、汇添富、万家各新增一次固定 public terms 页面取得；未登录或访问账户。

| 来源/角色 | Discovery / normalized facts | Raw retention | Periodic refresh |
| --- | --- | --- | --- |
| CSRC 固定快照来源 | 已读条款禁止未经许可更改、销售、租赁；没有据此虚构私人事实观察禁令或自动化许可 | 私有原始证据留存未获明示许可；原件不可变保存也不等同授权 | 仅新 manifest revision 的官方发布页/附件角色；端点/频率合同未准入 |
| 摩根、汇添富、万家及华夏声明线索 | 没有据版权或书面同意条款声称全部私人事实观察被禁；规范化事实的适用性仍需判断 | 书面同意条款列明复制/翻版/检索储存等动作，直接触及拟保留 raw 的动作；未取得同意 | 未得自动化/频率明示许可；复制响应适用问题未闭合 |
| 其余 13 个具有当前分类角色的管理人 | 本轮有界官方域 terms discovery 未建立适用的全站条款；没有把无检索结果视为许可 | UNKNOWN | UNKNOWN；不实施 |
| 富国 | 固定快照中只识别 513870 direct ETF 排除候选；保留其已有书面同意条款 | 若生产保留富国 raw，仍需处理该精确 retention 动作 | 未选择富国 current subscription 的周期角色；发现/排除证据不能自动产生此角色 |

华夏条款原件来自 `m.chinaamc.com`，不能不经适用性判断自动等同 `www.chinaamc.com` 每个公开法律材料端点的许可合同。其声明提到网站/客户端等范围，此处保留跨端点适用未决。投教、研究报告或已登录交易协议等搜索结果没有被移作公开 fund disclosure 的全站许可。

Recurring 状态仍 `NOT_ADMITTED_NOT_IMPLEMENTED`，source license obtained = false。用户的非商业风险接受与 UDR-004 retention 限期都不是来源许可；SOURCE-01/UDR-005 不转移。原有 normalized 730d、conditional raw 180d、unreferenced superseded 365d 以及 accepted/history/replay/pins 保护均未修改。

条款目前不是唯一阻断。先继续按既有规则关闭固定快照中的官方目标关系资格、份额与当前分类；生产来源动作再按受影响 provider 选择书面同意、权威适用性判断，或经治理批准且符合证据合同的替代 source/retention 设计。用户接受不能代替来源书面许可或覆盖明确禁止的动作。本轮不创建“仅差条款”的 SOURCE-02 promotion 提案，也不把 007896 的普通 FOF 持仓关系升级为新产品规则决定。

## 验证与交付边界

新增文件仅 `docs/work-units/SOURCE02-wave6-mapping-*`。新 raw、提取与作者脚本在 `D:/Asset Manage/continuation-evidence/source02-mapping-wave6-20261014`，不入 Git。验证应核对 XLSX 原始 hash/行码、82 唯一份额和分类保持、307 候选行回连、13 条边端点回连、terms raw hash/条款、UTF-8 JSON/CSV 和 Git diff 范围。Docs-only 未跑 full backend。fresh exact-SHA 独立 review 由根代理安排；普通 commit 只固定本轮证据，不 merge/push/main，不宣布 SOURCE PASS。
