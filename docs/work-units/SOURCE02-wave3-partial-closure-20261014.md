# SOURCE-02：第三轮有界资格与完整性评估

起点 main `7bd935539cd5cda058725586c08428f99281d606`；Product/Frontend V2、Architecture V8、Plan V5 不变。结论仍为 **SOURCE-02 NOT_PASS**。本包记录部分证据进展，不是 complete manifest，不授权 WU-014/WU-016，也不替换任何生产 accepted 版本。

[v9 精确份额表](SOURCE02-direct-sales-share-class-pool-20261014-v9.csv)保留 v8 的 82 行及全部旧列逐值不变，追加 wave3 列；有效分类读取 `wave3_classification`。[机器证据](SOURCE02-wave3-evidence-20261014.json)保存 26 行完整更新、独立发现范围、原件 locator/hash、两个原作者不可变 snapshot 及整合时重核的 116 个引用 artifact。未重新评估的旧闭合行明确标为继承 wave2 受审判断，不冒充本轮刷新。

| 有效分类 | wave2 | wave3 |
| --- | ---: | ---: |
| eligible | 20 | 22 |
| 临时全暂停排除 | 20 | 22 |
| 当期个人直销资格排除 | 0 | 2 |
| ETF 场内排除 | 15 | 15 |
| benchmark 不符排除 | 1 | 1 |
| required unresolved | 26 | 20 |
| 表内合计 | 82 | 82 |

排除总数为 18（15 ETF + 1 benchmark + 2 当期直销资格），不是在这三组之外再加 18。另有五个 missing exact-share vectors，仍不伪造为完整表行。

本轮六行分类变化：

- 大成 `000834 A / 008971 C`，CNY，转为 eligible。新保全完整 2025-10 招募书明确个人可经管理人官网/移动平台认购申购，目标为大成纳指100 ETF、benchmark 纳指100指数；2026-06-03 精确 A/C 公告规定 6 月 4 日起直销 APP/官网/微信/柜台每基金账户每份额申购与定投合计每日 ≤100 CNY，10 月 14 日主页仍逐 A/C 列示 100 元。正限额属于 eligible。完整 legal 实际为 2025-10，不能声称已保全 2026 最新完整版本；概要、当前公告/主页联合使用的限制保留在逐行事实中。目标 ETF 完整法定名称已明，numeric code UNKNOWN 不虚构。
- 广发 `000055 A / 006480 C`，USD 现汇，转为 temporary exclusion。精确 BaseInfo 的暂停、购买/网上购买/定投开关均关闭，与完整法律“网上直销仅限个人”、美元 A/C 最低 1 USD 的 otherwise 资格链联合。原暂停生效日 UNKNOWN，不套用 10 月 15 日人民币公告；全暂停不冒充原文明确的数值限额 0。
- 华安 `040047 USD现钞 / 040048 USD现汇`，为当期个人直销资格排除。当前法律明确直销不办理个人外币申购及美元现钞申购，不能归入 otherwise 个人可买的临时暂停。`PERMANENT_EXCLUSION` 仅表示当前受审 universe 的资格排除，不是未来永不可变的法律断言；限制生效日 UNKNOWN，保留修订能力。

其余 20 个未决：`003718 / 003722 / 012860 / 012861 / 012870 / 012871 / 016452 / 016453 / 016532 / 016533 / 016534 / 016535 / 017028 / 017642 / 019175 / 021000 / 021838 / 160213 / 161125 / 161130`。逐行仍保留 exact legal、个人直销、当前限制或来源冲突等缺口。易方达、嘉实百分号路径在现有 SourceSpec 前置检查被拒后没有解码绕过；摩根空销售表/币种冲突、已知 API/DNS 失败没有通过兄弟份额或第三方代销补成资格。

五个 missing vectors 仍为 `007721 / 018043 / 513110 / 019524 / 019736`。513110 已证实经理人华泰柏瑞保持不变；新官方上交所概要仅有发现线索，公网 DNS 门拒绝后没有原件，不能仅凭搜索摘要升级为 ETF 排除。天弘 HTTP 200 实际是访问验证页，未执行挑战，也未当业务页/条款正文。旧天弘 CDN、华泰柏瑞 DNS、宝盈 TLS 失败未重复请求，没有新增 exact-share 行或臆测 sibling。

## 完整性方法及仍必需的缺口

发现观察截止为 `2026-10-14T06:36:11.222204Z`（上海 14:36:11），不是证据已覆盖至该刻的声明。可复算方法是有限集合 union/diff：原监管主码骨架 + 两目标 ETF/经理人目录 + cutoff 后注册/更名/增类增量 + ETF 反向 feeder 关系，再逐精确份额取得原件法律身份及当前个人直销约束。没有建立全市场爬虫。

固定六组目标名称 token 重算 2026-06-30 官方 XLSX，仍得到原 40 个主码，82 行精确池覆盖其中 35 个。CSV candidate_code 的 53 个不同值包含 sibling 自身代码，不能称 53 个已覆盖骨架基金。

新保全证监会截至 2026-09-24 注册进度 XLS：普通 8525 行、变更 770 行、香港互认 22 行（各含表头），目标名命中 33+3+0=36。八个 decision 空白项是申请名称遗漏风险：南方标普联接、摩根标普 ETF、富国纳指联接、银华标普 ETF、中信保诚纳指、鹏华纳指 ETF、中欧纳指、东方红纳指；不是八个已成立基金，更不是八个 manifest 行。表中目标命中无 6 月 30 日后日期事件，仅是这些名称匹配行的负结果。页面“批准后次次移出”说明与实际保留 2021 年以来决定的工作簿不能被强行解释成完整生命周期表。

完整性仍 **REQUIRED_BLOCKING_NOT_CLOSED**：9 月 25 日至观察 cutoff 的增量、两指数当前 ETF/反向 feeder、名称未显指数的 feeder、增类/更名/benchmark 修订、兄弟份额和当前个人直销变化尚未取得完整证据。SSE/SZSE/NERIS 新精确入口被原公网 DNS 门阻止；没有重试、硬 IP 或安全绕过。26 行降为 20 行不会消除这些缺口。

## 重复使用、retention 与验证

本轮按 SOURCE-02 的法律身份及直销约束角色重读 CSRC、富国、摩根已保全条款，不继承 SOURCE-01 NAV 准入，也不把 UDR-004 retention 配置当来源许可。保留逐来源 prior-written-consent/复制存储传播及商业公开用途限制与解释不确定性；未声称明确来源授权，未把 copyright footer 自动等同对一切私人事实记录的全面禁止。多数经理人仍未取得单独权威条款；recurring production **NOT_ADMITTED_NOT_IMPLEMENTED**，完整 manifest、来源角色/端点/频率审查未闭合。本包也没有将 SOURCE-05 UDR-005 改写成其他来源许可。

既有保护保持：普通 normalized 约束 730 天；raw 180 天仅限已 durable parse/provenance 且无必要历史/回放/调查/reference pin；未引用 superseded universe 365 天；current/previous accepted、引用及 pinned 版本受保护。这里只写私人不可变证据，不写应用 DB/pins、不清理文件、不建立调度。

整合前已复算分类、82 唯一码、v8 全旧列逐值一致，并重核 116 个引用 artifact。原作者分别重核 30 个行证据原件和 84 个覆盖引用条目；重叠不相加冒充 unique 数。关键 PDF 完整物理页及脚注完成视觉核对，PNG/提取文本是派生物。fresh exact candidate 独立审查必须零实质后才普通集成，审查范围只限此局部包，不代表 SOURCE-02 PASS。

无 backend/frontend/.gpt-codex 或冻结正文变化。backend tree `b98b44f2904151f0aee7996c995145a5fd7147e9` 保持历史 1740 PASS 的受测树，本轮没有新全量回归。WU-014/WU-016 未实施，WU-020 前置未齐；scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/Gate9 UNCLAIMED。WU-031..038 继续 HOLD final Figma 与 V2 range/tolerance、cash denominator 语义对齐。

独立复核更正：初候选华安两代码现钞/现汇正文反转已按原件与原本正确的 JSON 更正；大成公告实际送出/签署日期为 2026-06-03，URL 的 20260602 目录不是公告日期。原作者 snapshot 原样保留，机器包 curation_corrections 与逐行事实覆盖旧标签；6 月 4 日生效、100 CNY 限额及分类不变。
