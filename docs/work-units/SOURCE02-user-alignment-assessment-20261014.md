# SOURCE02 v10 官方快照与申购证据评估候选

**SOURCE02 NOT_PASS；本文件是待 fresh independent review 的证据候选，不是生产 manifest、SOURCE PASS 或 WU 实施。** 基点 main `4714f46530fbf8f5b5b013e2057b26b73c3a046b`；当前 Product/Frontend V3、Architecture V10、Plan V7 已冻结发布。SOURCE02 语义来自已批 BCR-002/ACR-008/IPCR-005，后续 ACR-009/IPCR-006 仅增加独立 SOURCE05 quarantine 规则，不转移许可。

本轮新增 [v10 精确行评估矩阵](SOURCE02-direct-sales-assessment-20261014-v10.json)，按 eligibility 与 evidence_basis 分开记录，并包含七前提、原证明日期/原检查截止、逐字段 proof refs、restriction/limit、snapshot/version/cutoff/discovery/coverage。本次 revision 为 **assessment v10**，不是 accepted production manifest。旧 reviewed v9 的原始 CSV 和所有历史字段不改；没有替换 accepted complete manifest，也没有制造五缺口的份额行。

只有两份 NEW 仓库派生元数据镜像的引用 SHA 采用 `GIT_NORMALIZED_LF_BYTES`：绑定精确 Git 规范 LF 字节（或仅 CRLF→LF 的派生字节），不绑定任意 `core.autocrlf=true` checkout 原字节；官方 raw、外部作者原包、旧机器证据与 legacy v9/历史 CSV 的 SHA 全部继续绑定原始字节，绝不适用此新 policy。

| 新分类 | 已评估精确行 | 证据含义 |
| --- | ---: | --- |
| CURRENTLY_AVAILABLE / OFFICIAL_CURRENT_POSITIVE | 22 | 原受审资格与明确正限额/开放来源的有限观察继承；逐组复核原件，不是本轮22次刷新 |
| CURRENTLY_AVAILABLE / NO_CURRENT_RESTRICTION_PUBLISHED | 0 | 没有一条以失败访问或关键词未命中充当成功无限制检查 |
| TEMPORARY_CURRENT_EXCLUSION | 22 | 原受审大陆个人管理人自身直销资格与精确全面暂停证据继承 |
| INELIGIBLE | 18 | 2个人直销资格排除、15场内ETF单位、1benchmark不符；不从缺证据推排除 |
| UNRESOLVED | 20 | 新规则逐字段再评估后，实际资格/当前检查缺口仍在 |
| 合计 | 82 | 已评估精确行，**不是完整 in-scope 全集** |

22 个正面来源按八组复核：大成 A/C 的6月3日直销100元公告与原10月14日首页；招商各自 A/C 产品页“限额”和9月1日直销10元公告（9月2日生效）；华安9月23日人民币 A/C≤5元直销公告；万家9月28日 A+C 直销合计<100元及 exact 静态对象正常开放；广发10月13日人民币恢复及正限额（A/C10元、F100元）；摩根两产品7月27日人民币10元/美元1元精确公告及原受审当前来源/个人直销链；建信8月19日直销 A/C人民币50元、D人民币10元、美元 A/C1元公告及原当前版本目录/个人直销链。广发已知 **10月15日暂停**单列 future_constraint，不能把10月14日状态提前排除或无限延长。

旧 wave3 的部分字段只是继承占位。新矩阵从有效受审 closure/followup/wave2/wave3 字段和具体原件链取值，未知 manager/class/currency/target 仍明确未知并指向原记录。旧字段把 fetch 文本放入 effective_date 的地方只作为 legacy field 保存，不把抓取日冒充事件生效日。本轮总体评估截止 **2026-10-14T09:31:46.415711Z** 来自两作者包的有限评估截止；每行原 current-check/capture cutoff 保留，不能声称全部份额已检查至此时刻。

## 20 行与五缺口

[20行作者机器包](SOURCE02-user-alignment-unresolved-evidence-20261014.json)逐字段保留 identity/class/currency/benchmark-feeder-target。旧南方公告在新规则下可确立016452/A、016453/C、021000/I的历史精确个人管理人自身直销前提（最后正面日期2025-01-13）；当前官方表格仍空、状态来源仍不可完成检查，三行保持UNRESOLVED。国泰160213保留人民币、精确身份及原件未标字母的 `UNLABELLED_IN_DATED_SUMMARY`，不虚填 A 类。易方达迁移摘要不推机构专属或管理人全部永久关闭；摩根017642/019175币种/渠道缺口或冲突不被相邻份额正面证据覆盖。20行均不使用absence rule。

[快照/五缺口/条款机器包](SOURCE02-user-alignment-snapshot-evidence-20261014.json)含五项逐字段 source date、URL、path、hash、locator、实际检查和 remaining。两作者的外部原包字节/哈希均保持；新仓库派生 JSON 镜像仅将 CRLF 统一为 LF，结构和值逐项相同，矩阵分列 original_sha256 与 repository_copy_sha256，不混称镜像与原件哈希。`007721 / 018043 / 513110 / 019524 / 019736`仍为独立 missing main-code vectors，不能虚造 exact share rows。保留其官方历史名称/代码身份，513110管理人继续为华泰柏瑞；019524仅保留官方快照名称中 dated A 标签，完整法律 class/currency/target/direct/current 向量仍未齐。旧天弘WAF/CDN、华泰柏瑞DNS、宝盈TLS均为继承访问阻断，无本轮重试；“访问失败”不是“官网未发布限制”。

## 固定官方快照与实际完整性缺口

本 revision 选定证监会《公募基金产品索引（截至20260630）》：source identity `www.csrc.gov.cn` / `bm56000001/2021-00291601`；**snapshot version 2026-06-30**；官方发文字段 **2026-07-19**；网页 PubDate/生成字段 **2026-08-22 19:47:19**分别保留。当前中央官方发布入口及其直接链接完整 XLSX 已按既有 guarded transport 保全：1,062,379字节，SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`，与受审原件相同。快照作者实际原件截止 `2026-10-14T09:13:11.977109Z`。

latest identified/applicable 是本轮有界官方 discovery 的选定结论：实际取得的当前官方产品发布页仍指向此版本，未识别具体更晚冲突快照。相关名录页只返回空动态列表模板，有限搜索无后来命中也不构成全网保证；这些作为发现限制记录，不再要求证明任何地方无更晚版本或因未来发布永久不选快照。

完整附件有14,170主码。离线复算40名称候选、35已由82精确行覆盖、5missing不变。40包含已证标普500等权 benchmark mismatch 的096001，不能称为全目标数。**实际全目标基金/份额总数仍unknown**：选定快照内隐名 feeder、反向target关系及所需exact siblings映射未齐。闭合方式是充分官方 target/feeder权威集合或适用官方关系证据；未要求给全部14,170非目标基金逐一取得完整benchmark法律，也未启动这类扫描。

已移除旧开放世界阻断：无需滚动证明目录后任何地方均无新增，未来官方新增基金/份额/更名/联接关系进入新manifest revision，旧accepted/history不变。快照内20unresolved、5missing及实际target/关系映射仍为必要缺口。

## SOURCE02 recurring-use 与返回门槛

recurring-use **NOT_ADMITTED_NOT_IMPLEMENTED**，独立于snapshot完整性和申购分类。只复核保留的CSRC/富国/摩根条款；不移植SOURCE01/UDR005，不伪称明示生产复用许可。富国与摩根事前书面同意条款列举复制、检索系统储存、传送、分发及商业/公共用途，其对私人 recurring raw/provenance 留存的具体适用范围仍未闭合。其他SOURCE02来源的单独条款/角色端点频率准入未齐。版权或缺许可本身不被转换为明示许可或全面私人事实观察禁止；明确禁止拟议动作时停该精确来源/动作。既有私人、本地、单用户、少量事实/provenance、无转售/公开分发/外部feed/批量历史与retention/pins规则不改。

整合阶段新网络 **0**。继承两作者记录：快照3次guarded HTTP/3次200（完整XLSX是旧字节再保全），20行原件新请求0；web discovery只作为线索，内部实际HTTP数不可观察，不造总请求数。三条候选在SourceSpec前被拒而未请求，旧关闭host/literal不重试。所有旧证据/日期和作者哈希保持。

候选外部验证位置：`D:/Asset Manage/continuation-evidence/source02-user-alignment-integration-20261014/`。整合校验逐项核对53frozen正文/manifest、backend/ops/归档/旧v9不变、82唯一键、22/0/22/18/20 taxonomy、五missing不计为行、引用原件hash与日期/locator、正面22来源、diff--check和文档范围。本候选仅普通本地commit，fresh independent review仍pending；不push/merge或声称审查完成，不重跑未变化backend。历史1740只属原backend树。

SOURCE02未PASS，WU014/016/020未实施。SOURCE05 quarantine治理已published，但本候选无capture且具体工具审查pending，SOURCE05仍NOT_PASS；没有报价/raw/BodyStore/ledger变化。031..038仍HOLD formal Figma；scheduler/cleanup DISABLED；Release/Deployment NOT_PASSED；Gate8/Gate9 UNCLAIMED。
