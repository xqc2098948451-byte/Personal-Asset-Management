# SOURCE-02：第四轮有界补证，资格分类无变化

从 main `eaf7e25d40d9d869804c222771ad68cd3ac511f4` 继续；本包提交基点为 `c9c65ce817756073ef910c75aeadc14f7d67cc02`。Product/Frontend V2、Architecture V8、Plan V5 保持冻结。**SOURCE-02 NOT_PASS，WU-014/WU-016 未实施**。

[本轮机器证据](SOURCE02-wave4-evidence-20261014.json)记录20个未决行、5个缺失向量、完整性和来源角色的实际调查范围、原件/派生定位、两份不可变作者 snapshot 及147个整合时重核的引用 artifact（包含原件、派生和审查所需记录，不是147份新原件）。本轮无资格事实或分类变化，不复制一张相同 CSV；[受审 v9 精确矩阵](SOURCE02-direct-sales-share-class-pool-20261014-v9.csv)及其有效 `wave3_classification` 继续保持原 Git blob。

当前82行仍为22 eligible、22 temporary current exclusion、2当期个人直销资格排除、15 ETF场内排除、1 benchmark不符、20 required unresolved；排除合计18。新增 eligible/临时排除/其他排除/exact-share 行全部为0。旧 v9 及更早历史列/curation correction 未修改，也未替换任何 accepted complete manifest。

## 20个未决行

精确代码保持：`003718 / 003722 / 012860 / 012861 / 012870 / 012871 / 016452 / 016453 / 016532 / 016533 / 016534 / 016535 / 017028 / 017642 / 019175 / 021000 / 021838 / 160213 / 161125 / 161130`。

本轮新保全3份行研究 HTML：嘉实016532现代 fundNav、fundRecord，以及国泰一个官方公告分页。嘉实精确 A/CNY 标题可见，但关键法律/状态字段仍为未填模板；国泰搜索旧索引与当前公告分页内容不同，所需精确目标法律不在该页。模板/未命中不代表开放、暂停或不合资格。

摩根旧完整法律的现金转现汇流程、一般1USD最低额及销售机构条文完成6页物理PDF视觉复核；这些不是新法律版本，仍不解决017642当前自身美元现钞销售表空白，或019175当前首笔CNY/追加USD与法律USD最低额的来源冲突。未将现汇/RMB资格转移给现钞，也未自动修复来源币种。

易方达2026全份额暂停及零售直销迁移安排为新官方发现线索，未取得可准入 raw；新的 static.cninfo literal 被公网 DNS 门拒绝即停。迁移摘要描述过渡期、自主转托管，不能仅凭标题、持牌子公司或股权关系推出当前管理人已停止所有个人直销，更不能因此把8行全部改为排除。经理人官方直销的冻结口径未扩为其他销售机构。

南方原官方下载器 query 被原 SourceSpec 前置拒绝，没有拆 query、解码或构造替代路径。嘉实新 literal 与既有成功原件同主机，未重试旧 configuration.js 失败；国泰新 www 公告页不替代已关闭的 e 主机/API。既有易方达 API、其他相同失败 literal 不重试；网页发现摘要不替代保全原件。没有第三方代销资格取证、全市场爬虫或金融账户访问。

行研究观察截至 `2026-10-14T07:24:08.286817Z`，不是每份法律/限制已更新至该刻的声明。完整20行逐字段继承、remaining、URL/hash/physical-page或byte locator保存在机器包；24项引用重hash，其中16项原始 raw，3份新HTML及4组byte locator可复算。旧来源日期/生效日不会因本轮capture时刻变新。

## 五个缺失向量与完整性

`007721 / 018043 / 513110 / 019524 / 019736` 全部仍缺当前 exact legal/class/currency/benchmark/direct/status 向量。513110 经理人继续为华泰柏瑞，不退为未知，也不凭搜索摘要升级 ETF 排除。旧天弘 WAF/CDN、华泰柏瑞 DNS、宝盈 TLS、SSE/SZSE/NERIS 失败边界保持；不运行挑战或加 cookies。

覆盖组新增2份富国原件：513870官方详情页及其直接链接的旗下基金目录。详情只是既有ETF的一次新观察，不是新 fund 或某个missing vector的法律证明。目录显示900份额及分页，但保全首屏连已知513870都未覆盖；因此**零目标命中不能证明没有联接、新类或完整全集**。没有执行脚本生成目录 API。另一个官方 wap 披露 literal 被公网 DNS 门拒绝即停。

重新从完整缓存 CSRC XLSX/XLS 和 v9 CSV 复算结果未变：40个原始名称主码、35个被82精确行覆盖、5个缺失主码；截至09-24注册表33普通+3变更+0香港=36目标名称命中，其中8个decision空白仅是申请名称风险。没有将其变为8个已成立基金/精确行，也没有把匹配行无postJune日期当作无新增证明。

完整性仍 **REQUIRED_BLOCKING_NOT_CLOSED**：09-25至覆盖观察截止 `2026-10-14T07:19:34.538533Z` 的增量、07-01..09-24注册命中以外的成立/更名/增类、两指数当前ETF全集、反向feeder/名称不显目标的feeder、兄弟class/currency/benchmark修订及当前个人直销变化均未齐。两组观察时刻不构成权威覆盖截止。有限 union/diff 方法与已覆盖/未覆盖主码集合保存在 snapshot，没有重启全市场发现。

## recurring-use、retention 和门槛

按 SOURCE-02 的法律身份/当前直销约束/监管发现角色离线重读CSRC、富国、摩根原条款并保留各主机角色矩阵，未把 SOURCE-01 NAV 准入或 UDR-005 迁移为 SOURCE-02 许可。复制/检索存储/传送/商业公开用途及事先同意文字保持，解释不确定性不删减；缺明示许可不自动成为许可或对所有私人事实记录的全面禁止。没有取得新来源授权。

Recurring production 仍 **NOT_ADMITTED_NOT_IMPLEMENTED**：完整manifest及来源角色/端点/频率/条款边界未齐。原私人本地单用户少量事实/provenance范围、无转售/公开分发/外部feed/批量历史规则保持。UDR-004是retention配置，不是source license。

730天普通normalized、180天raw条件、365天未引用superseded universe，以及current/previous accepted、引用、历史语义回放和pins保护均未改；本轮只写私人证据，无应用DB/pins/清理/调度写入。源检查及必要引用的raw仍受保护。

本候选须fresh独立精确审查零实质后才普通集成；该PASS仅限补证记录准确性，不是SOURCE-02 PASS。backend/frontend/ops/.gpt-codex/冻结正文不变，backend tree `b98b44f2904151f0aee7996c995145a5fd7147e9`不变；没有新完整backend回归，历史1740不改称本轮验证。WU-014/016未实施，WU-020前置未齐；frontend031..038 HOLD final Figma/V2语义对齐；scheduler/cleanup DISABLED；Release/Deployment NOT_PASSED；Gate8/Gate9 UNCLAIMED。
