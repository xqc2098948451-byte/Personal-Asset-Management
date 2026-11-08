# Whole-branch source review — gold OTC

审查日期：2026-11-08。范围：BASE `2d22febe5f33d6653d17c7a496224ec9e6b88b12` → HEAD `ca574e95d5dba48caa8f96ffdfcf5d6c98cdbe30`。实际只读 HEAD 核对一致，审查开始时工作树干净。

指定审查包：`whole-source-review-ca574e9.txt`；SHA256 `b1b7268c14ab2d098479b6b4a934938b297876b61d42cb9d25248d6e4226c47a`。按文件边界分段审查；少数组合输出达到工具上限后，仅补读被截断的必要段落，没有重新生成整包。阅读 approved spec、plan、progress ledger/rulings、Task1/2/3 报告及 Task3 fix1 review；依 code-reviewer.md 执行本次唯一广义源码审查。无子代理，无 checkout/index/HEAD/分支修改，无网络/SSH/实际来源请求，无完整测试套件重跑。唯一仓库写入为本报告。

## Strengths

- 目录固定18父/43候选CNY份额，新增42个NAV合同且000307返回原合同；前端43代码集合、类别和分组与后端逐项一致。研究夹具与生产目录分开，没有运行值导入路径。160719在目录、NAV、名称与UI保持BASE；见 `backend/pam/market/gold_catalog.py:21`、`gold_nav.py:20`、`gold_nav.py:32`。
- 报告采用同一完整期间的①−③，保留报告自身基准说明；共同Au99.99计算与报告列分离。全池按已取得AVAILABLE报告统一切期，缺项不借用旧期，Decimal计算与前端BigInt排序保持精度；显式signed排序在分页前执行。见 `gold_returns.py:66`、`gold_store.py:309`、`frontend/src/features/gold/pool.ts:31`。
- 当前元数据与估值输入分离。新NAV仅按真实未归档Holding精确代码加入后续capture；旧capture不改。QDII未知开放安排阻止包括DAILY在内的自动模拟扣款；见 `gold_nav.py:24`、`backend/pam/jobs/trial_runtime.py:300`、`cash_simulation.py:25`。
- 三个gold lane复用原scheduler/dispatcher、host admission和PDF锁；旧calendar heavy_lanes封签未改，scope关闭保留原图。初采上下文共享单次claim、真实UTC窗口及133 EID/4 SGE/256MiB/79 PDF上限，不给三个collector各开新预算；父日费率机会在同一短事务竞争，旧成功不能覆盖未完成版本债务。源码原S/E与资源常量未扩大；原生进程树是否实际兑现仍属Task4。
- 不可变新市场表、证据FK、两端基准原文及失败/未完成尝试进入备份；旧schema作为明确前缀兼容。NAV身份闭包按出版时点而非缓存详情抓取时点判断，保留原T0。Task3已有隔离新库导入/原文重放及禁实时ORM断言，有实际测试证据而非仅模型镜像。

## Issues

### Critical (Must Fix)

无。

### Important (Should Fix)

### I1 — BASE未分级份额的报告准入在源码上不可达

- **位置**：`backend/pam/market/gold_store.py:61`、`:81`；调用点 `backend/pam/market/gold_collectors.py:452`。
- **问题**：所有gold_qdii先要求匹配 `([ACDEFI])类人民币份额(份额代码...)`，但160719的expected为 `('BASE','160719')`，不可能出现在该正则结果；后续表头又强制字母类别。概要已经验证该份额也不能解除阻断，因为run_returns每行仍要求本次identity_from_report成功才发布RETURN。
- **影响**：范围内唯一明确未分级基金永远不能取得季度/年度收益及两列比较；这不是某份实际报告尚未取得，而是任何文本都不能通过的源码缺口。
- **证据**：本次最小离线反例包含160719、明确人民币、完整2026Q3起止与算术正确六列；`parse_report`返回 `('160719','BASE','AVAILABLE','1.234')`，随后 `identity_from_report`返回None。未修改生产代码或访问来源。
- **修复方向**：为明确BASE单一份额建立严格的父/份额代码、人民币声明和无分类业绩表绑定路径；不得伪造A，也不得泛化成仅全文含人民币即通过。新增BASE完整报告正例及错误币种/错码反例，验证collector和archive replay共同成立。

### I2 — 合法可空/较长费率条款会使整个基金池前端解码失败

- **位置**：`frontend/src/features/gold/pool.ts:14`；生产者 `backend/pam/market/dividend_fee_parser.py:80`、`backend/pam/market/gold_store.py:176`；共享解码上限 `frontend/src/features/read/decode.ts:11`。
- **问题**：后端允许 `legal_fee_excerpt=null`，允许非空条款长度至20000；前端却使用非空`text`且该decoder上限16384。任一份额出现这些合法值时，整个43行响应抛INVALID_RESPONSE，已有独立有效报告/其他份额也不显示。
- **证据**：仅将真实1554168测试文本的两处费用段标题改成等义非匹配标题，`parse_fee`仍合法返回综合费率1.24及excerpt=None。前端内存TypeScript转译探针先确认原fixture解码成功，再分别设置null和16385字符，两者均拒绝为INVALID_RESPONSE。初次使用esbuild的探针因本地无该包未运行；改用现有typescript成功，未安装依赖或落地构建产物。
- **修复方向**：为该字段定义与后端一致的nullable及20000边界，不放宽金融数字合同或全局text。UI显示明确条款待核验状态。增加null、允许边界与超界的跨端合同断言。

### I3 — 解析失败的HTTP 200正文会成为永久复用缓存，阻断自然恢复

- **位置**：`backend/pam/market/gold_collectors.py:140`（document cached=True路径）、`:508`（SGE端点缓存）、`:535`（失败退避）。
- **问题**：缓存以URL+PRESENT为准，不区分已验证原文与上一次解析失败正文。SGE HTTP 200维护页/不完整HTML会先archive，再解析失败并退避；后续合法slot退避到期仍直接读取同一evidence，不再调用public_fetch，失败又续一小时。费用/报告的cached=True也会复用此前归档的非合格正文。
- **影响**：一次暂时性源响应异常可以令对应期间基准或文档永久PENDING，来源恢复也不能由正常调度修复。无需真实403发生即可触发；HTTP非2xx未归档分支与此不同。现有测试覆盖首轮403和合格缓存复用，未覆盖200失败正文→下轮来源恢复。
- **证据级别**：静态控制流确认，未访问实际来源或另建数据库复跑；`:508`查询后仅ev为None才发送，失败ev仍保留PRESENT且没有成功条件筛选。
- **修复方向**：仅将经相关身份/格式/端点校验的证据作为可复用缓存；失败原文及终态继续保留，退避后允许在既有slot/请求预算内重新取同一批准URL。不得删除旧证据、增加同轮重试或绕过403；新增一次失败→后轮恢复的定向回归。

### I4 — 非目录HTML被成功标记为“官方目录已检查，报告待披露”

- **位置**：`backend/pam/market/gold_collectors.py:397`、`:411`；被复用的 `backend/pam/market/fund_return_parsers.py:26`。
- **问题**：parse_report_catalogue只抽取匹配链接，既不验证详情页父身份，也不确认官方报告目录结构；任意UTF-8 HTML无匹配链接均返回[]。run_returns将“没有抛异常”标记catalog_ok=True，再给目标期间写SUCCEEDED/REPORT_NOT_DISCLOSED。
- **影响**：普通HTTP 200维护页、布局变更页甚至空table被断言为基金尚未披露，违反需有成功检查官方目录依据的状态合同。之前发现文档后的期间状态修复并未覆盖这个更早入口。
- **证据**：最小离线探针对 `<html><body>Temporary maintenance</body></html>` 和 `<table></table>` 均得到[]；源码随后明确进入not-disclosed终态。已有 `test_discovered_report_period_distinguishes_document_failure_from_not_disclosed` 使用空table作为not_disclosed正例，因而未识别此缺口。
- **修复方向**：在gold目录入口验证精确父身份与预期目录结构/明确空目录；合法目录无该期链接才报未披露。结构/身份不成立保存原文并用目录读取/解析待核验失败状态。优先gold专属前置验证，避免无关扩大共享解析器影响。

### Minor (Nice to Have)

### M1 — 历史全扫描继续保留为非阻断性能债务

- **位置**：`backend/pam/market/gold_store.py:308`、`:334`、`:348`；健康聚合 `backend/pam/api/collection_lane_health.py:29`。
- ledger中的deferredMinor成立：43行输出有界，但构建时读取全部历史revision/results/period attempts并逐行clean，健康聚合重复调用pool且可能触发额外证据查询。历史增长会提高Owner GET与健康读取延迟/内存。
- 当前仅43份额、试运行期限固定，尚无容量故障证据，不升级为本次阻断。后续应按key/所选period做DB侧latest/冲突查询，保留全历史与同刊期冲突语义；不要以删除原文或历史解决。

### M2 — 既有bundle与Playwright环境警告继续保留

- **位置**：`.superpowers/sdd/2026-11-07-gold-otc-completion/task-2-report.md:95`、`:105`。
- >500kB bundle警告与NO_COLOR/FORCE_COLOR警告均已有记录。本次未发现其造成新增业务回归的证据；不要求本功能额外拆包或改环境。它们并非消失或已修复，保持非阻断Minor，不重复构建/浏览器套件。

## Verification and recommendations

已有定向验证报告用于追踪实现证据，未当作本次重新运行：Task1 fix1 98 passed；Task2 fix1 25 frontend、2 browser及type/build/lint；Task3 fix1 47 passed。本次实际仅运行上述三类短离线探针及目录一致性读取，未运行pytest套件、完整build、浏览器、迁移或生产操作。裸源码/假输入探针不等于真实官方来源验收。

修复I1–I4后只执行相应最小回归与必要跨端/归档验证，再对精确修复diff复审。已有通过的其他领域、备份全集和原生工作不要重复执行；发布控制工具应独立绑定最终源码hash，不能继续以本HEAD宣称SOURCE PASS。

## Declined to judge

- 实际七角色loader、部署包封签、资源树父2560MiB/160%与采集池1280MiB/120%、Linux同源跨进程5.1秒/PDF并发1及截止回收：控制文件在仓库外publication中仍在构建，本次仅审源码接口，需单独exact-controls review/native proof。
- 实际43份额当前NAV/费用/报告覆盖、SGE公开历史入口是否可用及最近有效交易日的实际证明：未进行来源访问，仍PENDING；不能由合成表格、研究下载或403记录推出实采PASS。这里不重做已完成研究。
- 一次真实UTC受限初采、Owner真实session/API→UI解码、后续自然采集与自然估值：尚未执行，仍PENDING；本次发现的I1–I4是具体源码问题，并非用这些实际缺口替代源码审查。
- 同月实际完整备份/crypto、真实restore资格与历史backup UNKNOWN/restore OVERDUE：源码离线闭包不是实际备份证明，仍属Task4/既有独立门禁；不执行新crypto、清理或恢复。
- 09:38已验证的无关既有STOP/孤儿lease恢复：仅接受ledger边界，不重新审或重放恢复控制器；旧BackupRecord及失败包不改变。该恢复不构成gold部署、初采或备份证明。
- 非黄金域新增功能/系统级重构、第三方来源收费或权限扩展：不在本次批准范围。两台主机均不关机，未安排任何关机。

## Assessment

**Ready to merge? No — fixes required.** 本精确HEAD发现4项Important、0项Critical；SOURCE verdict为 **NEEDS FIXES**。整体分层、不可变保存、调度/捕获/备份接入方向一致，但BASE报告不可准入、前后端合法值合同不一致及失败来源状态/缓存问题会直接破坏批准功能，必须修复后再给源码通过结论。

**Publication readiness: PENDING / not authorized by this source verdict.** 实际控制审查、原生图与资源证明、真实初采、Owner读取、自然轮次及真实备份须分别保留其证据状态；源码修复通过也不自动把这些项目转PASS。

