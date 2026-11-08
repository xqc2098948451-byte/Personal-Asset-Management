# 黄金场外基金补全 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** 将18只黄金主基金的43个候选人民币场外份额接入官方采集、B口径双比较、黄金基金池和精确持仓NAV映射，完成受限真实验证与发布。

**Architecture:** 复用EID/原文/PDF/独立通道基础设施，增加黄金专属目录、不可变资料修订和scope；不把黄金装进红利数据类型。代码按领域采集、读取展示、运行备份三个可独立审查的交付实施，最后串行执行受审接入。

**Tech Stack:** Python/Django/SQLite、Vue/TypeScript/Vitest/Playwright，现有Linux user-systemd隔离运行。

**Spec:** `docs/superpowers/specs/2026-11-07-gold-otc-completion-design.md`（bfc314e，Owner已确认定稿继续实施）。

**Execution:** 实施者选择逐阶段实现与独立审查，在本聊天继续；不再重复询问已确认的范围、基准、两期规则及实施授权。无全量测试。

## Global Constraints

- 18父/43候选人民币份额；精确币种/路由核验后准入；美元、场内价格、黄金产业股票不纳入。
- B：同份官方季度/年度报告①−③为报告基准偏差；共同基准为人民币上金所Au99.99；两列独立可用/缺失，单位百分点，Decimal。
- 各只展示最近已取得的一份完整季度、一份完整年度；首次合格新期入库统一切期，尚缺行不回填旧期；原文/历史不删除。
- 精确份额代码映射；160719是未分级，不伪造A；000307复用原来源，个人份额/成本/确认/定投和旧估值不改。
- 18–22点基金轮次；费率月度成功一次、失败后续交易日18点补缺且原每日上限不变；报告20点沿用既有披露/周检规则。
- 同源5.1秒，HTTP≤30秒；普通900秒、重任务3000秒、最迟22:50；一个PDF；父2560MiB160%/采集池1280MiB120%保持。
- 阅读只读、匿名403，不读取/输出个人金额或凭据；无新crypto/恢复/清理/关机/费用/生产权限，S/E不变。
- 设计预览与研究原文不是运行数据；当前Au99.99旧历史入口403记录保留，不绕过来源限制、不用CFD替代。

## Review Focus

1. A/C同币种与同类美元行混在报告/PDF时，不能错配；160719无分类入口、空预留栏目不能误入库或永久失败（Task1）。
2. 部分报告新期入库、共同基准缺失或新份额不满一年，不能混期、等待全部才切期或隐藏另一有效列（Task1/2）。
3. 000307双scope重叠不能产生两个NAV来源，池中未持有基金不能进入个人资产；历史估值不读当前价格（Task1/2/3）。
4. 只有失败尝试/原文而无成功资料时，备份仍含证据与scope，旧包可恢复；角色加载图一致（Task3/4）。
5. 初采/高峰/停止时预算、真实UTC、业务写截止、同日重复与子进程回收不能绕过，缺失留待合法后轮（Task3/4）。

## Workspace and evidence

工作区D:/PAMDIV，feature/gold-otc-completion-20261107。固定Python：`D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe`。所有命令显式workdir；Windows输出使用`-X utf8`。复用现有依赖，不新建运行进程。

研究证据 `D:/Asset Manage/pam-gold-otc-20261107/`；`identity-inventory-20261107T121102Z.json`、`qdii-details/`、`qdii-documents/`、`common-benchmark/`。只读真实HTML/PDF可作测试输入，但运行值必须正式来源链路入库。当前服务器与前端身份以最新coordination/实际回执为准。

## Task 1: 黄金领域、精确来源、持久化与双比较

**Files:** create `backend/pam/market/gold_catalog.py`, `gold_nav.py`, `gold_scope.py`, `gold_data_models.py`, `gold_store.py`, `gold_collectors.py`, `gold_returns.py`, `data/gold-otc-scope-v1.json`, `migrations/0036_gold_fund_data_revisions.py`; modify source request白名单、models导出、现有通用NAV解析/选择扩展的最小入口；tests `backend/tests/collector/test_gold_funds.py`, `backend/tests/integration/test_gold_data.py`（如现有测试布局更细，可同前缀拆分）。

**Interfaces:**
- `gold_catalog.catalog() -> dict`：`parents`/`shares`精确身份，group=`domestic_gold|shanghai_gold|gold_qdii`，CNY；share_class=`A|C|D|E|F|I|BASE`；BASE只用于明确未分级160719。
- `gold_nav.resolve_contract(code)` 返回沿用NAVContract的单一官方合同；000307返回原合同；`new_codes()`仅42新增代码；严格原文解析输出现有NAV对象。
- `GoldEIDRequest` 支持精确detail、无分类/分类NAV、概要/报告目录、document，构造/发送均验证范围与边界，不产生任意URL抓取。
- `gold_scope.expected_manifest/install_scope/load_from_config/recheck_config/enabled/require_live_setting/require_setting` 沿现行可选封签scope协议；字段含明确代码、来源/路径/预算，旧runtime默认不启用。
- `GoldFundDataRevision` kind=`PROFILE|FEE|RETURN|BENCHMARK`，不可变业务key/payload_hash和FundReturnEvidence外键。
- `gold_store.pool(kind: str, *, at=None) -> dict` 仅接收`quarter|annual`；返回`groups`、`periods:{quarter,annual}`（未取得为null）、`selected_kind`、全部有界`rows`。每行含code/name/manager/share_class/currency/group、nav、fees、comparison与来源/日期/缺项原因。此函数仅ORM读，不采集、不创建数据；Task2据实际样例定义TS合同。
- `gold_collectors.run_nav/run_fees/run_returns` 使用与现有collector一致的关键字参数`slot,store,owners(仅NAV需要),guard,write_guard,transport=None`，可由Task3绑定job；成功/失败/unchanged均有持久终态，已有目录与不可变原文复用。
- `gold_returns`从同报告解析①/③与配方/版本，按整个池最近合格季度/年度选择；Au99.99期间端点收益独立计算。只允许固定官方历史入口，不绕403。
- 用一个同前缀JSON API样例夹具记下`pool()`的最终键/类型，报告文件需给Task2/3可直接调用的签名与样例路径。

- [x] Step1 写RED测试：国内空占位、嘉实BASE路由、同类USD隔离/错码、000307去重；新季度只有一行时全池切期、旧行空缺、新份额缺年、基准版本、两列独立、精确百分点、失败证据保留。
- [x] Step2 运行新增测试确认真实缺功能失败，保留日志，不把环境配置错误作为RED。
- [x] Step3 实现上述合同；复用现有报告`include_benchmark`、概要费率与NAV归档/冲突语义，避免改动原不可变载荷；gold-only范围前向扩展原文验证。
- [x] Step4 跑新增及直接受影响NAV/报告/费用有限测试、迁移检查；用真实研究HTML和至少实际QDII概要核验，不只用自造与实现同形的输入。
- [x] Step5 提交自有文件，报告测试/签名/实采未执行项，不修改jobs/backup/frontend/API入口（留给后续任务）。

## Task 2: 黄金只读API、基金池与持仓映射展示

**Files:** create `backend/pam/api/gold_pool.py`, `frontend/src/features/gold/GoldFundPool.vue`, `pool.ts`, `pool.spec.ts`；modify API路由、GoldView、黄金合同、必要HoldingsTable/ManualControls/Dca名称映射入口；tests相应gold API/前端定向测试。

**Interfaces:** consumes Task1 `gold_store.pool(kind,at=None)`和其样例。Produces `GET /api/v1/gold/fund-pool/?kind=quarter|annual`，沿现有Owner envelope/鉴权；现有gold/holdings wire数字合同不能放宽。当前元数据可通过新pool code映射供持仓/表单/定投显示，不重写历史值。

- [x] Step1 RED：匿名403、Owner只读、两期各最多一项、未知金额不冒充0；分类/搜索/排序在10条分页前、缺项最后、两列独立；gold代码查找显示名称/类别，000307原显示不退化。
- [x] Step2 新增测试应因缺API/组件失败；禁止为低影响样式创建大量镜像测试。
- [x] Step3 实现五列（代码名称/管理人/综合费率/报告基准偏差/Au99.99相对收益），黄金三组与全部、类别搜索；B固定；最近季度/年度实际标签和待采集原因；费率按需展开。用户确认的v3草图为布局依据，去掉设计选择/演示值。
- [x] Step4 代码输入精确绑定目录；个人事实保存逻辑保持，池中代码不自动变持仓；当前NAV只能用于相应当前捕获批次。避免前端估值补算。
- [x] Step5 跑gold相关Vitest、类型检查、构建及1440/390有界浏览器交互；只跑相关后端API测试，不重跑614项全量前端。
- [x] Step6 提交自有文件与报告。现有其它页面保持，记录真实认证E2E尚未验证等限制。

## Task 3: 作业、计算选取、日历、监控与备份闭包

**Files:** modify `jobs/collection_schedule.py`, `calendar_collection_policy.py`, `collection_dispatch.py`, `collection_worker.py`, `trial_runtime.py`及实际通道注册/loader；calculation输入合同与gold NAV选择；新增 `backup/gold_data.py`并接入现有split contract/restore/schema兼容；相关runtime-map加载、健康聚合及目标回归。

**Interfaces:** consumes Task1 goldscope及run三入口、模型与NAV合同；produces三个gold job（`gold-nav-refresh`, `gold-fee-refresh`, `gold-return-refresh`）对应独立lane，沿原唯一scheduler。新增范围纳入实际七角色图、manifest、scope和备份入口；新增profile/scope不可重写原profile、RC、S/E。

- [x] Step1 RED：gold独立通道/正确18–22/费率失败后续交易日18/报告20；普通900重3000且原slotfloor不放宽；原同源锁/PDF单进程/祖先预算；未配置QDII开放依据不得自动扣款。
- [x] Step2 RED：已持有新gold code能选唯一精确NAV进入估值，000307仍原来源；43条池数据不产生个人事实；旧run不读当前NAV。
- [x] Step3 RED：GoldData/尝试/原文的备份证据闭包；仅失败数据亦入包；旧schema包兼容；新目录离线恢复与精确重放，不执行新的加密/真实恢复资格。
- [x] Step4 实现最小前向接入，goldscope未安装时原13defs/12enabled/16lane行为不改。数据新鲜度不捏造披露期限，缺参数与来源故障分列。
- [x] Step5 本地有限回归/旧包兼容定向测试完成；实际Linux隔离图、祖先预算及进程回收按Task4精确接入门禁验证，未提前宣称通过。规范化检查仅元数据，不输出个人金额或credentials。
- [x] Step6 提交自有文件与报告；完整同月真实备份仍独立PENDING，不能标PASS。

## Task 4: 精确接入、一次受限初采、实际核验与仓库收尾

**Files:** 本任务外部证据根的candidate/manifest/精确PLAN/controller/tests/receipt；仓库`docs/implementation/GOLD-OTC-COMPLETION-20261107.md`、证据脱敏JSON、DEVELOPMENT_STATUS。

**Interfaces:** consumes Task1–3已审查源码与绿色定向检查，实际主机/coordination最新版本，不绑定已过期假定。Produces原生图验证、精确独审计划、一次实际受限活动、前后端实际读取、清晰PASS/PENDING/FAIL统计与source/manifest身份。

- [ ] Step1 全分支审查源码、迁移、备份、前端合同；问题只做必要修复与受影响回归。
- [ ] Step2 读取当前服务/租约/DB元数据/独立monitor及coordination，已有controller时只读；确定实际基线，预备可回收/保留数据的精确方案，不重放旧脚本。
- [ ] Step3 打包精确来源代码及静态树，原生Linux只读图/loader/owner GET/备份投影验证；用真实记录绑定迁移与job写集/资源/期限。部署工具本身定向测试，独立审查后才执行。
- [ ] Step4 受限初采清单覆盖新增必要原文、已耗机会/原文缓存先查；固定代码/路径/请求/字节/PDF/CPU/墙钟和业务写截止。旧000307不重复，既有源机会不清零，同源全局门控仍用主机既有机制；Au历史403保留并止步，不无界换源或重试。
- [ ] Step5 实际检查HTTP→解析→不可变入库→Owner API→前端数据解码；个人事实不改。新数据捕获后的自然估值、下一合法自然采集与完整备份各自独立判定，无证据保持PENDING。
- [ ] Step6 更新仓库状态/实采覆盖/缺项及本任务ledger，独立实际集成审查；正式40/44/WU042与原期限不变，不关机、不自动生产。

## Plan self-review

每项设计均落于以上四任务；实现共享接口以Task1返回夹具为准并向后续任务交接。UI与业务不共享伪造运行值。设计中的共同基准403是待验证来源缺口，不能以图/UI测试/部署通过代替真实来源成功。具体现场清单由实际状态生成并独审，不在设计阶段编造controller输入hash或提前签实际PASS。
