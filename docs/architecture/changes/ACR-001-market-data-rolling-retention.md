# ACR-001 — Public Market Data Rolling Retention & Safe GC

Baseline: `ARCHITECTURE_BASELINE_V2`

Status: `FROZEN / READY FOR PUBLICATION`

Type: `ARCHITECTURE CHANGE RECORD / ACCEPTED / INCORPORATED / DOCS ONLY`

Governance: `MANUAL_GIT_GOVERNANCE`

Repository: `xqc2098948451-byte/Personal-Asset-Management`

Starting main: `234d0888aad8786b2e1f024b87d15e8736566f2c`

Initial candidate: `5e97dac0590ed8b099d11ce6644493d48017680e`；Reviewed semantic HEAD / freeze work parent: `f159bc7f3bf18c4aaaf4751677ba68821a90b2dd`；本轮只新增一笔普通 freeze work commit。

Current published baseline: `ARCHITECTURE_BASELINE_V1`

Publication: `PENDING / NOT PUBLISHED`；本ACR已纳入V2冻结正文，本轮不发布manifest或修改DEVELOPMENT_STATUS。

## ACR-01 原因、旧行为与决策边界

用户决定公开行情不必永久保存。V1 的 DB-03 笼统禁止更新/删除 accepted market observation，DB-04 通过 input IDs 和原始证据引用保存历史，BR-01/02/03 要求恢复被引用证据及旧计算。这些规则没有区分“记录存在时不可变”与“记录永久留存”，容易使行情及大响应体持续累积。

新行为为可配置滚动保留、显式保护、唯一 retention 服务 GC 边界、历史产物独立证据契约。空间收益以减少逻辑行数和响应体为主；当前计算、陈旧兜底、活动窗口及个人业务历史的正确性优先，保护可能使实际保留时间长于名义期限，不能承诺固定磁盘上限。

`IMMUTABLE != PERMANENTLY RETAINED`：公开 observation/evidence 在存在期间不得静默原地改写；源更正仍追加 revision。满足本 ACR 架构删除条件的公开数据可以删除。证据 body 可用性属于独立、可审计的生命周期状态，不改变已接受内容/hash。

冻结产品要求来源、日期、可靠性、历史、快照和策略绑定，并未要求每条公开行情/响应永久保存。本ACR保持这些要求，未发现 Product Baseline 冲突；若独立复核发现真实冲突，STOP 并返回 GPT，不修改产品规则。Account facts、StrategyVersion、audit、snapshot/report/amendment 的强历史规则保持。

WU-009 已集成；WU-010～WU-044 均未授权。本轮只固定已评审架构的冻结正文，无应用实现、模型、迁移、collector、scheduler、cleanup job 或 manifest publication；不合并 main，不修改 DEVELOPMENT_STATUS、产品冻结文件、docs/implementation/**、.gpt-codex/** 或 investment-framework。

## ACR-02 数据分类

| 类别 | 对象 | 保留与删除规则 |
| --- | --- | --- |
| A 永久 / 非市场 GC 业务历史 | Holding/HoldingRevision、CashPosition revisions、DCAPlan revisions、AccountConfirmation、account audit、StrategyVersion/parameters/activation、风险评估/解除历史、snapshot/report/amendment、其他个人历史事实 | 市场 retention 无权更新或删除；普通业务沿用归档/追加历史规则 |
| B 滚动公开观测 | NAV、FX、bond quotes、index、purchase/QDII constraints、时效性 metadata、满足保护条件的 universe snapshot versions | 按类别配置期限并逐条验证全部保护条件；当前完整 universe manifest/成员依赖受保护 |
| C 长期低频参考资料 | instrument identity、bond contractual terms/conventions revisions、source registry、calendar definitions/versions | 不套用高频行情期限；活跃持仓、当前计算或历史所需版本和必要证据继续保留；任何未来清理须另行证明依赖安全 |

InstrumentMetadataRevision 的分类按语义确定：身份/合同/惯例属于 C，随时变化的状态可属于 B。同表或相同采集来源不代表生命周期相同。市场 GC 不清理备份包；备份包保留策略独立。

## ACR-03 确定性 GC 资格与并发保护

对候选 r，在固定 `run_started_at`、已验证 policy version、保护快照和 data/protection generation 下，必须同时成立：

1. r 是允许 retention 管理的 B 类；r 的有效业务日期严格早于该类别 cutoff。cutoff 使用声明的日期字段、时区/calendar 与期限计算，边界等于 cutoff 时保留；日期或规则未知时不删。不能用重抓 fetched_at 替代 observation as_of_date。
2. r 不被当前估值、当前风险或正在读取/计算/发布的 run 所需；包括 FX 在 NAV/估值日期之前的有效 floor 输入、完整 universe 和成员、必要派生依赖。
3. r 不属于任一已声明活动计算窗口及其边界/前置样本/调整依赖。
4. r 不是活跃 instrument/source/semantic key 的 latest accepted fallback；也不是当前来源优先级选择或历史 as-of 查询所需的更早兜底。
5. r 不涉及未解决来源 conflict/correction，包括双方证据及消解所需 lineage。
6. r 没有任何有效 retention pin；r 不被当前 release/source-validation artifact 的证据有效期需要。
7. r 不被要求原件的 durable object、必要参考版本、backup/read lease 或其他已登记依赖引用；仅有已完整固化的历史 provenance identity/hash 不构成对原行的 live FK。
8. 所有保护都能完整、确定地解析；删前事务内重新校验 policy/protection/data generation、lease/fencing、FK 与以上条件，不能仅依据事务外候选列表执行。

任一条件不满足或不确定即 `PROTECTED / SKIPPED`。不允许孤立的 `DELETE WHERE as_of_date < cutoff`，不允许 UI/API 任意删除端点、普通业务删除级联或 collector 删除权限；retention service 是唯一授权 GC 边界。限制外键禁止悬空引用，不能通过关 foreign_keys、清 FK 或改历史 payload 绕过保护。

计算/发布服务须在解析输入的同一一致性边界登记读保护，不能先读未保护 ID 再补 pin。并发新持仓、策略/窗口、来源更正、pin、body reference 或备份建立使保护版本失效，旧候选必须重查。恢复后 lease 失效不等于保护自动失效；失联 owner 的临时 pin 先协调，再释放。保护解析失败时跳过受影响 scope；无法界定影响范围时整轮停止删除并显示健康原因。

## ACR-04 Latest STALE fallback 与活动窗口

保护每个活跃 `instrument + source + semantic key` 的最新 accepted valid observation。semantic key 至少区分 share class、currency、quote side、price basis/unit、FX pair/reference type、index identity/return type、constraint scope；具体字段按数据类别 schema 声明。活跃范围来自当前持仓、可用基金池/显示范围与计算依赖，不能只看最近有无新抓取。日期并列按既有 accepted revision/correction/source-selection 协议确定，不由 GC 发明金融选择规则；无法唯一判断时保留所有相关候选。

最后有效 NAV 已 500 天且无新 accepted NAV 时，即使超名义期限也必须保留其值、真实日期、source/provenance 及判断可靠性必需的证据，避免 `STALE -> MISSING`。GC 不刷新日期，不重写 Data Status；原本无有效数据或原本存在 conflict 仍按原规则判断。

计算服务声明 `required-history window/horizon`：owner/rule/calculator version、instrument/source/semantic scope、起止边界、calendar、所需完整性、前置/边界样本和调整资料、有效期/生命周期。覆盖 drawdown、NAV/index 历史和未来已授权 rolling analysis；retention 消费声明，不决定金融分析期限。月末 snapshot 尚未捕获、确认窗口及正在运行的历史查询所需输入同样受保护。

窗口与名义 retention 冲突时保留窗口内输入、拒绝相应删除并显示配置/维护问题；不能缩短窗口、关规则或制造完整序列。已发生的原始缺口仍按计算规则降级。扩大窗口不能恢复已 GC 的数据；启用前检查所需序列，不足则显式不可评估或由另行授权的可靠重新采集补全，不能声称已具备历史。

## ACR-05 历史产物独立证据契约

MonthlySnapshot、HistoricalReport、RiskAssessment/ResolvedRiskEvent 及其 amendment 在发布时保存自足、版本化 immutable payload/manifest。正常契约必须紧凑，历史 integrity 不要求把完整旧 public-market time series 复制进每份 snapshot/report；至少包括：

- 原计算值、单位、状态、reason、coverage、unknown_rules/known_findings 和冻结展示内容；历史报告引用明确 snapshot/assessment IDs。
- 原 StrategyVersion ID/hash、strategy/calculator/rule/schema/canonicalization/hash algorithm versions。
- source/provenance identities、必要 source registry revision、instrument/share class/currency/quote semantic/unit information、业务输入日期向量、captured_at/calculated_at。
- account/convention revision IDs 与必要长期资料；market observation/evidence/revision/content-hash 等 provenance identities 作为逻辑身份，GC 后不要求相同 live row 存在。
- 固化 compact canonical leaf digests/summaries、input-set root/hash、输出 payload hash，以及可独立重算的 manifest hash；digest 绑定原输入的身份/日期/语义/单位/版本与数值，不只绑定易变 URL，但不要求保存完整 normalized row 或 full historical sequence。
- 如适用，窗口起止、calendar/完整性、调整规则、序列样本数/输入 root；原件与 amendment 链各自 hash 和 original/previous 引用。

发布必须先证明 manifest 自足、引用分类明确，再解除仅为构建产物建立的临时保护。历史读取和完整性验证不联表要求旧市场行/body；保存的叶摘要和 manifest 可核对 input root、输出/manifest hash 以及仍保留的来源/业务绑定，可信根由不可变发布记录和一致性备份 manifest 交叉保护。hash 能检测与保留可信根不一致的变化，不凭单一可改 hash 声称可验证已不存在 body 的内容或证明来源真实。

默认 snapshot/report storage 不为 exact replay 复制整段 NAV/index series，也不把每条完整旧 normalized row 当成必备历史字段。完整 normalized rows / complete series / raw bodies 仅在 EXPLICIT_HISTORICAL_EVIDENCE 或其他有效 pin/active requirement 明确要求时保留于受保护输入/证据集合；不由普通 artifact integrity 隐式恢复无限期 full-series 留存。

`HISTORICAL ARTIFACT INTEGRITY` 是硬要求：GC 后仍可读、不可变、绑定原策略/算法/日期/source、可校验、可追加更正。`FULL RE-EXECUTION FROM EVERY OLD PUBLIC MARKET ROW` 是另一种能力，默认不要求永久留存全部输入。精确重放需要显式 `EXPLICIT_HISTORICAL_EVIDENCE` pin，覆盖全部 normalized rows、必要 raw body、参考版本和算法/规则资料；仅 pin 一条行情或一个 hash 不保证重放。GC 后缺原输入时标明 replay/evidence unavailable，禁止拿新行情、新策略或零值补旧输入。

更正仍保存 original、corrected、corrected_at、optional reason 和原历史策略，独立 correction run 记录输入与算法。旧输入不全时只在有明确可验证更正证据/输入时形成新 amendment；否则说明无法重算，不覆盖原产物。生命周期可用性在独立 metadata 中体现，不能回写原 manifest/hash。

<a id="acr-run-lifecycle"></a>
### ValuationRun / CalculatedMetric 引用生命周期

| 阶段 | 必须满足的 reference/protection 语义 |
| --- | --- |
| A CURRENT / IN-FLIGHT RUN | run及所属CalculatedMetric的全部market inputs有强逻辑保护；输入解析与登记保护保持一致性，GC不能删所需行/证据 |
| B RUN PUBLISHED INTO DURABLE HISTORY | snapshot/report/risk历史artifact先完成durable publication并校验自足紧凑manifest/hash；之后才可解除仅为构建/旧run存在的临时live-input保护。run仍current或其他owner/window/pin有效时继续保护 |
| C SUPERSEDED NON-HISTORICAL RUN | 旧run完成/放弃且不再current/in-flight、无durable owner要求原件时，经owner/generation重查释放临时边；若保留run/metric，market provenance只需逻辑identities/hashes，不因run行存在永久pin每条旧行情，不要求live FK；只有显式durable owner/pin要求原件时保留强依赖 |
| D run/metric行自身生命周期 | 未来是否清理这些行属于独立决策，本ACR不实施或授权run/CalculatedMetric行清理 |

immutable input manifest 从初始设计即区分逻辑provenance identity 与独立temporary required-input边；解除边要协调版本/lease、审计，不改写run/历史payload/hash。旧run既不能无条件阻止market GC，也不能在GC后留下dangling required FK。仍有真实原件依赖时必须保留，不得用关闭FK/删除必要边绕过保护；legacy强FK无法分类时先fail closed，待无损转换验证。此契约对每个CalculatedMetric的market依赖同样适用；精确replay pin单独覆盖完整输入。

## ACR-06 Retention pin 语义

Pin 是一等保护概念；本ACR不创建表/model。逻辑或未来持久化表达都须包含 `target identity/scope`、`class/reason`、owner/reference、created_at、可选 expires_at、durable/temporary、policy/protection version、是否要求 body/整组依赖，以及释放原因/时间的审计。

| Class | 保护对象与释放条件 |
| --- | --- |
| CURRENT_CALCULATION | 当前及 in-flight valuation/risk、历史捕获所需输入；引用/发布转换原子完成后 owner 可释放临时 pin，当前依赖仍受逻辑保护 |
| REQUIRED_HISTORY_WINDOW | calculator 声明的完整窗口/边界依赖；窗口 owner 显式更新或退役后重查 |
| LATEST_ACCEPTED_FALLBACK | 活跃 instrument/source/semantic key 的最新 accepted 及必要 fallback 依赖；新有效 accepted 数据发布/活跃范围改变后重查 |
| UNRESOLVED_CONFLICT | 未解决双方观测、revision/correction lineage 及所需原始 body；消解流程完成并证明无其他 owner 后释放 |
| SOURCE_VALIDATION | Gate3/来源校验/contract fixture 所需行、metadata/body及来源核对资料；release/validation owner 明确其有效窗口结束后释放 |
| EXPLICIT_HISTORICAL_EVIDENCE | 指定历史审计或精确重放证据集合；默认 durable，无隐式 TTL，显式解除且无其他依赖后才可 GC |

临时 pin 的到期只是释放候选：owner 仍运行、持久对象仍要求原件或状态不明时继续保护；已按 ACR-05 固化的逻辑 provenance identity/hash 不自动延长旧run临时pin。durable pin 不随进程退出消失；自动逻辑保护与显式 pin 取并集。任何未知 target、expiry/owner 或保护查询错误均 fail closed；不能借超时清除保护。

## ACR-07 Raw evidence metadata/body 与内容寻址

RawMarketEvidence 分离 immutable 来源/完整性 metadata 与大响应 body。metadata 保存 source/request fingerprint、as_of/fetched dates、content_hash、MIME/type、size、adapter/parser version 及原始逻辑 body identity；可用性记录保存 `PRESENT / PRUNING / PRUNED`、prune reason/time/job/policy。PRUNING 是可恢复内部状态，读取不得声称 body 可用，PRUNED 是明确的预期缺席；意外缺失/损坏 PRESENT body 属于完整性错误。

body 可采用较短独立保留期限。过期但 pin/活跃消费需要 body 时仍保留；仅保留 metadata/hash 的对象须显式声明不再要求 body，不能通过隐式断引用删文件。body 所用日期字段与 cutoff 由 policy 声明，日期未知不剪除。仍用于 provenance 的 metadata/hash 和历史 manifest 继续保留；不再有任何依赖的 metadata 未来才可按完整 GC 资格删除。

内容寻址按内容 hash 去重；相同字节只需一个 body，物理可用性状态以共享 body identity 为准，相关 metadata 不得对同一 body 给出矛盾状态。多个请求/观测保留各自独立 source/date/semantic metadata，不能因相同内容合并不同来源事实。普通保留记录的有效 body reference 与所有 body pin 共同保护文件；只剩显式 metadata-only references 才不要求物理 body。H 类测试中的“任一保留引用”指仍有效的 body reference；metadata 身份引用不伪装文件可用。

只有所有关联 body 保留期限均已满足、没有有效 retained body reference/pin、没有 backup/read lease 且保护可证明完整时，才允许物理删除。不能仅靠缓存 refcount 或 observation 单表计数。共享 body 的一个 observation 到期不授权移除其他记录所需 body。

SQLite 与文件系统没有共同事务。未来需持久 prune intent/checkpoint：在短事务中验证保护并标 PRUNING、阻止新增/读取 body 依赖；事务外移除受控 hash 路径文件；最终短事务验证并记 PRUNED。并发 collector 同 hash 再次引用须等待协调或原子恢复完整文件后才能声明 PRESENT；失效 lease 不授权重复破坏文件。中断发生在任一步均可幂等重试/协调，hash/来源 metadata 不变，错误不得将必要证据记为正常过期；文件已不存在的合法 retry 可完成 PRUNED。

## ACR-08 配置、后台任务与失败

Retention 是版本化 operational/system configuration，独立于 StrategyVersion/投资参数和 freshness 阈值；修改不会创建投资策略版本或重写业务日期。支持按类别 observation retention、raw body retention、universe version retention、cleanup batch size/运行时间预算、调度 cadence、可选空间/维护阈值。验证单位、正值/合法范围、时区、日期依据和与 required-history 的冲突；未配置/不合法/未知时禁删并记录问题。本 ACR 不确定任意最终天数；默认期限和预算须在 WU-012 执行前作为后续实现/用户决策确定，批大小/维护阈值由实际规模验证。

未来 `MarketDataRetentionJob` 使用既有单 scheduler、JobRun/lease/fencing，流程为：

1. 加载并校验 policy/version，固定 run time。
2. 计算分类 cutoff。
3. 完整解析保护/pins、窗口、fallback、durable dependencies、backup/read leases。
4. 以 `(category, effective_date, stable_id)` 确定顺序识别候选并保存 bounded checkpoint。
5. 每个短事务重查保护/版本，分有限批删除 observation 及同一逻辑观测的从属行；仅 retention 可执行，不 cascade 删除共享证据/业务历史。
6. 按独立 body 资格剪除 orphan/已释放全部 body references 的响应体，采用 ACR-07 的可恢复状态机。
7. 验证受影响 FK、body availability、当前输入和历史完整性；规模较大的完整 integrity 检查独立维护，不能将所有写入锁在长事务。
8. 保存本轮 cutoff/policy/protection version、实际批次 counts、checkpoint、跳过/错误摘要，不把意图数量当完成数量。
9. 发布 maintenance health result；下一轮从 checkpoint/实际存储状态安全恢复。

任务须 idempotent、bounded、retry-safe、single-scheduler compatible、short-transaction；主动让出 SQLite writer，资源/锁争用有界重试/skip，尽可能不阻塞正常计算。允许已验证批次完成而后续失败，未提交批次回滚，未能删除的数据留存；整体不得误报全部成功。重复 run 不重复破坏、漏账或伪造刷新日期。

删除失败只产生 maintenance/storage warning，不直接导致 Investment Risk RED、Data Status MISSING/CONFLICT 或 valuation NOT_EVALUATED；原本业务数据问题仍由原规则判断。若清理误删必要输入、破坏 FK/hash/body 可用性，则是 system health/integrity correctness failure：停止受影响 GC/发布、保留证据并按独立恢复流程处理，不把损坏伪装成正常过期。

## ACR-09 SQLite、迁移、备份与回退

SQLite 删除行控制逻辑数据规模，空闲页面可重用，数据库文件不一定即时缩小；不每轮 VACUUM，不改变 DELETE journal、WAL、DB 技术线或 auto_vacuum 设置。[SQLite VACUUM 官方说明](https://www.sqlite.org/lang_vacuum.html)、[auto_vacuum 语义](https://www.sqlite.org/pragma.html#pragma_auto_vacuum)。

若以后提供物理压缩，须独立维护入口：明确空间/健康阈值、已校验可恢复备份和当前 integrity 前置条件、维护窗口/写入协调、足够临时磁盘与失败回退。具体空间预算按当时 SQLite/runtime 和 DB 实测决定，不能低估重建需要；失败保留原库/安全副本，不自动压缩重试或宣称文件已缩小。本轮无 VACUUM 执行/实现。

未来 schema 需区分 observation 不可变与 retention-authorized deletion、metadata/body lifecycle、保护 metadata、manifest 自足 provenance identity 与 live FK。既有历史产物若仍要求原行/body，在逐件验证自足契约前全部 pin，禁止为了 GC 改写原 payload/root/hash；可追加兼容证据封套并保留原件，无法无损转换则继续保护。WU-001～009 的业务/策略守卫不放宽，本次没有 schema migration。

Backup 包括账户/业务历史、策略、snapshots/reports/amendments、当前 retained market rows、必要/pinned body 和证据 metadata、reference/source/calendar versions、retention policy/config、pins/protection/lifecycle metadata 及 manifest。已在备份 cutoff 前合法 GC 的公开行/body 不要求复活；package 明确 PRESENT/PRUNED 与保留集合。

Backup lease 必须先阻止相关 body prune/ref transition，再用 Online Backup 获得 DB 快照、从副本生成要复制的 PRESENT/required body 集合并保护直到复制/hash 校验完成；不能先复制 DB 再以 live 引用作唯一依据。PRUNING intent 未协调时不能发布 READY 包。备份完成后 live GC 不得改变该独立包；包内文件按包 manifest 验证，不受 live retention 影响。此为跨 DB/file 一致性契约，不替换 [Online Backup](https://www.sqlite.org/backup.html) 协议。

Restore PASS 须证明：当前估值/风险/声明窗口有必要保留输入（原有缺口不被伪造为完整）、最新 STALE fallback 仍存在且日期/语义未变、历史原件/策略/算法/manifest/hash/amendment 可读可校验、pins及必要证据保留、policy/protection/lifecycle 一致、FK/integrity 与包集合匹配。合法 PRUNED 或已到期删除不导致 FAIL；PRESENT/required/pinned 意外缺失必须 FAIL。旧计算精确重放仅在完整输入仍保留或已显式 pin 时验证；不能以已知失去 replay 能力否定仍有效的历史产物完整性。

回退：本ACR未实施，可用普通 revert 提交撤回冻结工作文档，不 amend/rebase 历史。未来实施可先禁用 GC 并保留现有数据/新 metadata，再回退代码；删除无法凭配置回退恢复，仅能从明确仍含该数据的备份恢复或另行验证重新采集，不保证还原来源当时响应。旧代码若假定所有历史 live rows/body 都在，须兼容性检查后才可回退，禁止无条件 schema downgrade。备份/RPO/RTO 既有用户决策仍未被本 ACR 代签。

## ACR-10 来源验证、未来测试与健康

Gate3/source-validation artifact 和 archived contract fixtures 是 release/validation 证据，按 owner 的独立有效窗口保护，不等于普通行情保留期。SOURCE_VALIDATION pin 覆盖所需 row、metadata/body、parser/source versions 与人工核对资料；owner 明确不再需要后才进入普通 GC 资格检查。本冻结工作不声明真实源或部署 Gate PASS。

未来 A～T 必测矩阵及补充并发/恢复用例见 [TEST-06](../10-testing-strategy.md#test-06)：A～N覆盖旧无引用删、近期保留、500 天 fallback、窗口/pin/conflict、body剪除/共享、幂等/中断、维护失败、GC后历史/恢复、激进策略拒删；O～T补充current/in-flight run保护、superseded逻辑引用不永久pin且无dangling required FK、普通manifest无full-series复制、精确replay pin保留完整依赖、合法PRUNED restore允许与required/PRESENT意外缺失拒绝。还须覆盖 backup/GC 同时运行、新 pin/新持仓/窗口变化、文件 prune 各崩溃点、未知保护和 cutoff 边界。

System Health 暴露 last retention run/start/end/status、policy/cutoff、candidate count、deleted observation count、pruned body count/bytes、protected/skipped count/reasons、按类别/semantic scope 的 oldest retained date、current DB/body storage usage、cleanup failure/reason/checkpoint。计数必须来自实际提交与文件结果，未知显示 UNKNOWN；maintenance/storage 与 Investment Risk 分离，不增加导航或通知。

## ACR-11 受影响架构与需求

| 文档 / section | 变更及必要性 |
| --- | --- |
| [README / ARCH-SCOPE](../README.md#arch-scope) | 明确 V1 仍为已发布基线、当前工作副本为V2冻结正文待publication，ACR 入口及停止点 |
| [01 / AS-06](../01-system-architecture.md#as-06) | retention 唯一 GC 服务与 health 边界，计算/backup 的保护依赖 |
| [02 / DM-01、DM-06、DM-07](../02-domain-model.md#dm-07) | 身份/hash追溯、紧凑历史契约、ValuationRun/CalculatedMetric生命周期 |
| [03 / DB-02～DB-06](../03-database-design.md#db-06) | metadata/body、限制 FK/GC权限、紧凑历史引用、run保护/释放、迁移/物理容量 |
| [05 / MD-03、MD-05～MD-08](../05-market-data-architecture.md#md-06) | 统一资格、fallback/window/pins、证据生命周期、配置/验证保护 |
| [06 / RC-01、RC-07](../06-risk-calculation-engine.md#rc-07) | required-history 声明与确定性重放适用条件，历史 integrity 独立 |
| [08 / JOB-02、JOB-04、JOB-05](../08-background-jobs.md#job-05) | 未来 retention job、安全 retry 与 maintenance 指标 |
| [09 / SEC-04、SEC-05](../09-security.md#sec-04) | 私有证据safe-path/唯一retention删除边界；[SEC-05](../09-security.md#sec-05)区分合法PRUNED与必要/PRESENT意外缺失的restore语义 |
| [10 / TEST-03、TEST-04、TEST-06](../10-testing-strategy.md#test-06) | A～T、并发/文件中断、compact/run lifecycle、Gate3/4/5/7边界 |
| [11 / BR-01～BR-05](../11-backup-recovery.md#br-05) | GC 后一致包、预期缺席、保护/历史/当前状态恢复 |
| [12 / DEPLOY-02、DEPLOY-05～DEPLOY-06](../12-deployment-design.md#deploy-06) | 运维配置/持久目录、独立可选压缩与冻结工作停止点 |
| [13 / MAP-03](../13-requirements-mapping.md#map-03) | 73/73 原映射保留，新增 retention 横向影响映射 |

确切受影响 Requirement IDs（29 个）：SYS-003、SYS-004、SYS-008、SYS-010、UI-006、UI-007、EQ-003、EQ-004、EQ-007、EQ-009、BOND-003、BOND-005、BOND-006、GOLD-004、RISK-001、RISK-002、RISK-003、RISK-007、HIST-001、HIST-002、HIST-003、HIST-004、OPS-001、OPS-002、OPS-004、OPS-005、OPS-006、OPS-007、OPS-DEPLOY-001。均为满足现有需求的存储/正确性架构变化，不新增或修改产品 ID。

本轮SEC修正保持原有私有资料/安全路径/禁金融凭证规则，仅补齐现有OPS-001/002、SYS-010、HIST-003、OPS-DEPLOY-001所需的retention/restore边界；compact/run生命周期和health/runtime影响也落在上述既有集合。显式核对仍为同29个affected IDs、原73行主映射不变，没有新增冻结产品需求。

ADR-003 的 SQLite/并发选择与 ADR-009 的 immutable/source adapter 选择无需改变：immutability 不等于永久留存，实际生命周期在本 ACR 定义；没有技术决策冲突，不修改 ADR。实现计划中的旧引用/rollback/replay 要求留给后续 amendment，不能据架构冻结擅自实施。

## ACR-12 后续 Implementation Plan 影响表

下表只是待批准后的计划修订输入。docs/implementation/** 本轮不改；实现责任分配、依赖与验收须后续独立批准，表中 WU 不获得授权。

| WU | 后续 amendment 必须评估的影响 / 验收 |
| --- | --- |
| [WU-012](../../implementation/WORK_UNITS.md#wu-012) Public Market Data Foundation | 基础契约增加 class/key、policy/protection、metadata/body、内容寻址/availability 和 retention 唯一删除权；修改笼统禁止删除的表述；执行前确定默认期限/预算及 pin 表达/manifest schema |
| [WU-013](../../implementation/WORK_UNITS.md#wu-013) Fund NAV/metadata/QDII | 逐份额/currency/source latest fallback、QDII周期与 constraint 修订；区分身份资料 C 和时效数据 B，失败不造新日期 |
| [WU-014](../../implementation/WORK_UNITS.md#wu-014) OTC universe | 当前完整 manifest/成员依赖和覆盖证据保护；旧 version 仅在无 pin/引用时删，不能破坏全市场 coverage |
| [WU-015](../../implementation/WORK_UNITS.md#wu-015) index/gold/FX | index variant/FX pair/unit semantic key、NAV 时点 floor 输入和所需序列/窗口保护 |
| [WU-017](../../implementation/WORK_UNITS.md#wu-017) ABC Bond Market Treasure | 两侧/净全价/单位/日期独立 fallback、未解决 conflict/修正证据，500 天类陈旧场景 |
| [WU-018](../../implementation/WORK_UNITS.md#wu-018) bond contract/conventions | 低频长期资料不套报价期限；当前/历史合同 revision、必要公告证据不可被误剪 |
| [WU-019](../../implementation/WORK_UNITS.md#wu-019) scheduler | future MarketDataRetentionJob 运行记录、fencing/checkpoint、保护版本协调与短事务预算；具体 job 接入责任由计划修订确定 |
| [WU-020](../../implementation/WORK_UNITS.md#wu-020) refresh jobs | 发布/新 pin 与 GC 同步，body hash 去重/重建协调；collector 无删除权限，刷新失败保留 fallback |
| [WU-021](../../implementation/WORK_UNITS.md#wu-021) valuation/risk publication | 显式输入保护/required-history、窗口边界和发布前版本校验；ValuationRun/CalculatedMetric current/in-flight强保护，durable history先发布compact manifest/hash再释放临时边；superseded非历史run保留逻辑identities/hashes而不永久pin或产生dangling required FK；回归O/P，run行自身清理另决；维护失败不改双状态 |
| [WU-022](../../implementation/WORK_UNITS.md#wu-022) monthly snapshot | cutoff/确认窗口输入保护；自足 manifest/input root/hash，发布后按引用类型释放临时 pin，GC 后原件不变 |
| [WU-023](../../implementation/WORK_UNITS.md#wu-023) reports/amendments | 原策略/算法/date/source/hash 绑定与 original/amendment chain；GC 后可读校验、缺输入 replay 显式受限，不能覆盖 |
| [WU-026](../../implementation/WORK_UNITS.md#wu-026) History Read / Amendment APIs | 需收紧数据访问/验收测试，不需新增HTTP资源或业务schema：HistoryDTO读取WU-022/023已自足的compact artifact/原件/amendment链，不live-join已GC市场行/body；GC后GET/hash/原策略不变，更正缺replay输入时明确限制、不拿新行情补旧输入；加入L/Q/S/T相关API回归 |
| [WU-027](../../implementation/WORK_UNITS.md#wu-027) system health/settings | 运维 retention config、实际 cleanup metrics、policy/window conflict 和 integrity failure 区分；不新增产品导航/通知 |
| [WU-038](../../implementation/WORK_UNITS.md#wu-038) Frontend System Settings & Health | 必须amend原八类JOB-04字段假设：既有系统设置页及component/E2E测试消费扩展SystemHealthDTO/AllowedSettingsDTO的retention maintenance/storage/config health、实际counts/unknown/skipped/failure；与WU-027联验、不暴露raw路径/secret，不产生投资风险或新导航/通知 |
| [WU-039](../../implementation/WORK_UNITS.md#wu-039) backup/restore | backup lease/PRUNING 协调、retained/pinned/config/metadata 一致包、PRUNED 预期缺席、限定 replay 测试、GC 后 restore 场景 |
| [WU-040](../../implementation/WORK_UNITS.md#wu-040) Local Production-like Native Runtime | 必须amend DEPLOY-02/06的持久data-root/retention config/pins/lifecycle与maintenance runtime验收：完整retention-capable单scheduler安全start/stop/status、PRUNING/checkpoint恢复、backup/read lease协调，release切换保留这些数据区域；锁/权限/Windows路径/失败回退在同local RC联验，不自动migration或VACUUM |
| [WU-041](../../implementation/WORK_UNITS.md#wu-041) automated RC | A～T 及并发/中断自动矩阵；73 条回归/权限/锁/历史与恢复证据仍绑定同 RC，不能 fixture 代 live |
| [WU-042](../../implementation/WORK_UNITS.md#wu-042) Gates 2–7 | Gate2 实际单 scheduler retention；Gate3 独立证据保护；Gate4 FK/持久化；Gate5 GC 后真实 restore；Gate6 health/history 展示；Gate7 retry/degraded 行为；受影响旧证据须重验 |

## ACR-13 未决项与交付停止点

无已识别 Product Baseline 冲突或本轮文档阻断。待后续决定：各类期限/默认值、预算/cadence；semantic schema 与窗口声明接口；pin 持久化及 owner 协调；canonical input/manifest/hash schema 和历史兼容封套；精确 replay 的显式保留范围；Gate3 证据有效窗口；压缩阈值/维护入口/磁盘预算。架构安全不变量已固定，具体 schema/参数须在相应 WU 执行前落实，尤其 WU-012；不能将未决期限当无限制删除许可。

`ACR-001 FINAL INDEPENDENT REVIEW PASS` 已批准语义HEAD `f159bc7f3bf18c4aaaf4751677ba68821a90b2dd`。本ACR是ARCHITECTURE_BASELINE_V2的ACCEPTED / INCORPORATED冻结架构记录，Status=FROZEN / READY FOR PUBLICATION；本轮返回 `ARCHITECTURE_BASELINE_V2_FREEZE_WORK_READY_FOR_VERIFICATION`。后续架构 publication/manifest 与 Implementation Plan amendment 均另行授权；本轮不声称publication已验证、计划已更新、retention/GC已实现。

next_action: Return Architecture V2 freeze work to GPT. Do not merge main. Do not publish manifest. Do not begin WU-010.
