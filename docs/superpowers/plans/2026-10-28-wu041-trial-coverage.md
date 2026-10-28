# WU041 Trial Coverage Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. 本草案由子代理只读准备；实施、review与发布由主代理统一编排，不据此新增代理。

**Goal:** 在已发布trial-profile合同下交付79需求/A–T/RC02可核验的完整自动报告，只有最终RC全部fresh通过才产生`TRIAL_AUTOMATED_TESTS_PASS`。

**Architecture:** 以数据化coverage map连接冻结责任、确定性oracle、实际收集node与原生JUnit；以测试专用合成DB导出连接现有域/持久化断言和实际HTTP/browser。平台中立runner负责隔离前置检查、顺序执行和fail-closed聚合，既有生产API、前端页面和业务算法保持现有接口。

**Tech Stack:** 既有Python3.13/pytest9.1.1/pytest-django4.14.0、SQLite磁盘库、Django5.2.18/Waitress3.0.2、Node24/npm11.19.0、Vitest5.0.3、Playwright1.64.0；Python stdlib JSON/XML/hash/AST/subprocess。不添加测试依赖。

**Spec:** `docs/superpowers/specs/2026-10-28-wu041-wu042-one-month-trial.md`；本地只读源`99e07c967917b9f6571ea59852955caa0729b9da`；外部证据根`D:/Asset Manage/wu041-wu042-trial-20261028/wu041-audit.md/.json`；`docs/implementation/WORK_UNITS.md:1216`、`docs/architecture/10-testing-strategy.md:65,139,169`。Owner已选择trial-profile 041/042；Product11/Architecture25/Plan22尚待主代理发布。本计划须在其发布后核对实际manifest/hash，不能把预期版本写成已发布。

## Global Constraints

- 三任务，总体只有coverage数据/测试fixture/测试runner/证据，不新增生产endpoint、UI样式、业务算法或依赖。
- 状态使用`TRIAL_AUTOMATED_TESTS_PASS`；`formal_gate1=NOT_CLAIMED`、`gate5=BLOCKED_INDEPENDENT_COPY`、`production_authorized=false`。trial与正式Gate1是独立字段，任一缺失/冲突拒绝PASS。
- 每个79需求保留唯一primary及既有supporting；A–T核心retention不得skip/xfail。治理/禁止能力的negative oracle可以是静态检查，但必须如实标层级。
- 新代码后最终RC必须fresh Linux完整backend、完整Vitest/typecheck/lint/build/E2E。3470/3skip、311/59及107历史结果只用于开发定位，不能累加或继承为新最终PASS。
- 网络命名空间、无默认路由、host工具、资源上限由主代理用既有namespace/tools launch；runner只校验给定上下文、默认拒绝范围不明，不创建namespace/提权/安装组件或更改主机网络。
- 所有DB/body/secret均为scratch合成资料；不读取live DB、web.env或真实账户。失败证据留存，清理只限runner创建并验证包含于scratch的路径。
- 不插入pytest observer/hook写进度文件；stdout/stderr在启动前打开、原生JUnit/reporters写结果。明确测试主体导出合成fixture是必要测试行为，不是跨测试观察器。

## Review Focus

- 79 ID齐全但正反例共指一个无关assertion：任务1拒绝空oracle并绑定符号、assertion行段/指纹及独立review，不把结构检查当语义证明。
- 参数title重名/换行/Unicode或JUnit class/name转换歧义：任务3必须一一关联native node inventory，缺失/重复/歧义拒绝。
- RC02浏览器route mock伪装真实HTTP：任务2禁止API route.fulfill；记录真实服务PID、DB path/hash与实际HTTP DTO。
- fixture导出过程意外连live DB/使用真实密钥：任务2/3检查绝对scratch根、canonical DB变量唯一、合成marker、空legacy变量及无生产配置加载。
- 所有单项exit0却collect不全、核心skip、绑定变化或命令被终止：任务3以集合/状态/绑定联合判定，不能只读取总数。

## 文件与共享接口

所有路径相对repo，除最后证据输出目录：

- `backend/tests/release/{__init__.py,test_frozen_requirements.py,test_release_regressions.py,test_browser_fixtures.py,browser_fixture.py}`：映射回归、精确缺口、合成DB导出。
- `frontend/tests/release.spec.ts`、`frontend/src/features/risk/risk.spec.ts`：实际HTTP七矩阵及必要组件补齐；修改后者只增断言/fixture用例。
- `ops/server/test_release.py`、`backend/tests/release/test_release_runner.py`：平台中立runner和pure aggregator负例；不执行既有现场operator脚本。
- `docs/implementation/evidence/WU-041/{coverage-map.schema.json,requirements-test-map.json,retention-test-map.json,rc02-cases.json,README.md}`：稳定输入/解释；fresh报告/完整原始XML在外部scratch，审阅后只提交脱敏hash索引。
- 复用`ops/server/release-candidate.schema.json`的ReleaseCandidateManifest字段；新增trial report使用独立对象，不把现有正式字段改成PASS。

共享接口约定：

```python
# ops/server/test_release.py; dict只使用经closed schema验证的JSON对象
validate_coverage_maps(requirements: dict, retention: dict, inventory: dict, repo: Path) -> list[dict]
read_native_results(inventory: dict, reports: dict[str, Path]) -> dict
verify_bindings(repo: Path, supplied_manifest: dict, scratch: Path) -> dict
aggregate_trial_report(bindings: dict, inventory: dict, results: dict, coverage: dict) -> dict
run_trial_release(repo: Path, scratch: Path, manifest: Path, host_attestation: Path) -> int
# backend/tests/release/browser_fixture.py; 只在明确测试主体/pytest作用域内调用
export_rc02_case(env: dict, case: dict, target: Path) -> dict
```

`inventory`顶层`schema_version=1`，suite键固定`backend/vitest/playwright`；每项`{node_id,path,symbol,title_path,parameter_id,platform}`，关联键是suite+node_id，不能只用title。

`host_attestation`由主代理产生并绑定当前launch：`execution_id,linux_namespace_id,default_route=false,uid,resource_limits,tool_versions,scratch_root,source_commit,recorded_at`。runner再读本进程namespace/default route/cwd/工具版本核对，不能只信JSON的false。CI可用独立scratch/local loopback实现同等无外网scope；不得自动放开host网络来让测试变绿。

## Task 1：79需求与A–T机器合同

**Files:** 新增上列schema/map/README和`backend/tests/release/test_frozen_requirements.py`；在`ops/server/test_release.py`实现纯`validate_coverage_maps`。数据从audit JSON的79 primary/supporting开始，逐条读真实断言后填写，禁止批量根据文件名自授覆盖。

**Interfaces:** 消费已发布治理manifest和native inventory；生产`coverage_validation={status,requirements:79,retention_cases:20,missing,unknown,duplicate,uncollected,invalid_oracles,platform_exclusions}`，供任务3聚合。

输入schema：closed topkeys `schema_version=1,profile=trial,authority,requirements`。每需求为`id,primary,supporting,positive_case_ids,negative_case_ids,cases`；case含`case_id,suite,node_id,layer,polarity,oracle,assertion_ref,fixture_refs,platforms,core_retention`。`layer`枚举`static/unit/calculation/database/integration/api/component/e2e`；`oracle={kind,reference,expected,assertions}`，kind为`frozen_contract/independent_vector/hand_calculation/invariant`；reference必须有效章节/向量出处，expected不能来自被测函数的运行输出。assertion_ref包含实际文件、symbol、行段与源片段SHA256，review仍负责语义正确性。

A–T map复用case引用，恰好20唯一字母及`owner_wus,core_case_ids,supplemental_case_ids,required_results`。每项required_results显式列断言，如P的`superseded_not_pinned/no_dangling_fk/manifest_immutable`；不能只关联通用retention文件。补充条目包括unknown owner/policy/cutoff/generation/path/shared-body/FX floor/current universe/long-term contract/source-validation pin。

- [ ] 写RED tests：79缺一/多一、primary不符、positive或negative空、unknown symbol/node、参数未收集、oracle空/复制实际结果、只给文件无node、A–T漏T/重复A、核心skip均拒绝；中文title和同title不同文件能精确区分。
- [ ] 用`python -m pytest tests/release/test_frozen_requirements.py -q -p no:cacheprovider`确认这些负例在实现前按预期失败；保存native回执。
- [ ] 实现closed schema和纯校验，逐条填写79映射及A–T/补充矩阵。允许同一实际case为不同需求提供相关断言，禁止同一映射关系重复计数；反例可与正例参数共用函数但必须是不同node及不同oracle。
- [ ] 同命令GREEN，并核对既有冻结映射79 ID/primary/44WU/100edge完全不变。manual review逐条确认oracle与源断言一致；结构GREEN不能替代此review。
- [ ] 独立提交任务1输入/纯校验及其native报告；此时状态只能`COVERAGE_MAP_VALIDATED`，不得自动测试PASS。

**验收:** 79需求各有正反例有效node+oracle；A–T20及补充条目可精确反查；缺项mutation均非零退出。计划不要求每条需求都四层，但RC02七case的domain/API/component/E2E各层需有明确case引用。

## Task 2：真实HTTP/DB/browser七矩阵与精确retention缺口

**Files:** 新增`rc02-cases.json`、`browser_fixture.py`、`test_browser_fixtures.py`、`test_release_regressions.py`、`frontend/tests/release.spec.ts`；必要时只增改现有`backend/tests/api/test_risk_goal_contracts.py`和component risk spec。实现前逐一比对audit指向的已有测试；K/M/N/T若已有同等完整断言则映射并复用，不重复补测。

**Interfaces:** 使用`asset_env`/`publication_env`、`persist_synthetic_risk`、现有实际RiskAssessment/CurrentAssessment和auth/CSRF；不调用pytest fixture decorated函数。`test_browser_fixtures.py`在pytest fixture内调用`export_rc02_case`，把七份合成DB通过SQLite backup导出到`PAM_RELEASE_FIXTURE_ROOT`下各自新目录，完全关闭写连接后输出case manifest。导出前仅给合成owner设置fixture密码，核对所有JobDefinition保持disabled；导出库若缺合成marker或仍有enabled jobs则拒绝。未设此变量时只用自身tmp_path。导出密码是fixture专用随机值，仅在外部私有manifest，不进Git/最终报告；不要用真实账户密码。

固定七oracle：A RED+critical unknown→RED，B YELLOW+critical unknown→NOT_EVALUATED，C YELLOW完整→YELLOW，D all GREEN→GREEN，E all critical unknown→NOT_EVALUATED，F RED+YELLOW→RED，G reliable GREEN+STALE→GREEN/DataStatus=STALE。每case保存独立expected known/unknown IDs、coverage计数、true dates/reasons，与域输出分开；不得让输出本身成为expected。

- [ ] 写七case RED：补API显式RED+YELLOW；domain已有六参数+G可映射，component补齐缺case；`test_export_rc02_http_browser_fixture`参数七case验证导出DB重开FK/integrity及存储结果与独立oracle吻合。
- [ ] 用选定release/API/component测试确认预期失败，随后实现最小fixture导出。所有辅助代码位于tests，不能新增fixture写入业务endpoint；真实数据发布仍走现有服务/持久模型。
- [ ] Playwright七case用导出DB启动自己的真实Waitress（参考strategy.spec.ts既有bootstrap），通过已有login/CSRF取得session，再真实GET `/api/v1/risk/`并打开`/risk`及必要`/overview`。使用现有127.0.0.1:8000代理、4173 app和4174 manual harness；仅在port空闲时占用，只结束本test拥有PID。七份DB顺序切换server或七个独立owned server，不能写current pointer跨case污染。
- [ ] Playwright断言UI状态/DataStatus、known/unknown rule IDs与计数、覆盖完整性、原因和真实日期；component补充条目覆盖不可见于UI的DTO细节。不拦截/fulfill auth或API；原生HTTP response、DB hash、PID/port/namespace和case ID进入外部附件。必要断言与UI实际展示契约相符，不增加UI字段。
- [ ] 对K/M/N/T逐项先写最小RED并核对已有等价断言：K注入权限/IO失败，估值/risk/DataStatus前后不变、maintenance warning且文件/行保留；M用实际进程/锁协调backup lease、GC、同hash collector，不使用sleep猜时序，核对快照body集合；N aggressive policy保留活动窗口/边界且rule仍启用/窗口长度不改；T完整合成包分别缺required/pinned/PRESENT body，包含manifest/hash重绑反例，restore/integrity拒绝且不重标PRUNED，S合法PRUNED正例保留。
- [ ] targeted GREEN后更新task1映射，提交测试/fixture改动。若发现业务实现真实缺陷，最小修复返回所属WU审查，再形成新RC；不得减断言或把失败标skip求绿。

**验收:** 七矩阵由同一独立oracle连接四层，其中API/browser是真实HTTP+合成磁盘DB；K/M/N/T每个required result有已review精确断言。fixture只落scratch，无外网、live DB或生产API/UI变更。

## Task 3：统一runner与最终fresh收口

**Files:** 完成`ops/server/test_release.py`和`test_release_runner.py`，README描述命令/报告；fresh输出到主代理指定外部`<scratch>/report.json`、`bindings.json`、`inventory/*`、`junit/*`、`logs/*`、`fixtures/*`、`artifact-index.json`。

**Interfaces:** CLI固定为`python ops/server/test_release.py --profile trial --repo ABS --scratch ABS --manifest ABS --host-attestation ABS`。`--validate-only`只结构核对且报告`NOT_RUN`，不能PASS。实现入口returns 0仅最终`TRIAL_AUTOMATED_TESTS_PASS`；任何测试、绑定、集合、核心skip失败returns非零。正常平台不适用项需exact node+reason+platform allowlist，Linux三Windows dev入口可保留；unexpected skip/xfail拒绝。

- [ ] 写pure aggregator RED：exit0但漏node、重复/extra node、被终止/超时、JUnit缺失/截断、结果与命令exit冲突、原生class/name二义、核心skip、xfail/xpass、binding漂移、只有旧报告、false formal gate、profile不是trial、scratch symlink/escape、canonical/legacy DB变量冲突均拒绝；`report`必须保留原exit，不改写失败历史。
- [ ] targeted RED确认后，实现preflight/bindings/原生inventory/JUnit关联/聚合；在runner测试中使用静态合成XML/JSON和fake command result，不启动全套或真实来源。
- [ ] bindings核对：最终source commit/tree与测试source；Git tracked状态；`backend/requirements.lock`、`backend/requirements-test.lock`、`frontend/package-lock.json`、实际Python/Node/npm/SQLite/host tools/platform dependency inventory；dist file SHA256（build后）、schema migrations完整集合、calculator/rule/adapter源及registry版本、config schema和有效合成config版本/hash、source registry manifest与禁用job/cleanup状态。采用既有RC source/bindings字段，附新的test profile/hash。输入绑定前后不一致FAIL；运行生成的dist按build后定义，不能与build前不存在文件比较。
- [ ] fresh执行前用已锁工具native list/help核实当前Vitest5/Playwright1.64的收集和JUnit flag，不猜CLI。pytest `--collect-only -q`和Playwright native `--list --reporter=json`/Vitest native list只作为inventory；格式无法无歧义解析就FAIL并修adapter，不能fallback总数。收集时preflight同样隔离，不触liveDB。
- [ ] 主代理用既有no-route namespace/tools启动最终LinuxRC：一条完整backend进程运行 `python -m pytest -vv -p no:cacheprovider --basetemp=<scratch>/pytest --junitxml=<scratch>/junit/backend.xml`，预先打开stdout/stderr；再完整`npm run typecheck`、`npm run lint`、`npm run build`、完整Vitest原生JUnit、完整Playwright原生JUnit。PAM_RELEASE_FIXTURE_ROOT连接task2 full-backend导出与browser消费。内存/CPU/磁盘/时限按主代理现有host资源合同，不因长耗时悄悄拆段。
- [ ] 将native testcase按收集inventory对应的suite+node_id唯一关联。pytest native `(classname,name)`只能经过预先算出的无歧义映射反解；JS以file/project/title_path关联，不能靠截断title。`collected == completed ∪ approved_platform_excluded`，每node只计一次，缺漏/重复/额外/错误阶段均FAIL。严禁采用3473+107等历史相加或用fresh小段替代这次full。
- [ ] 完成exact-tree独立review及最终runtime/test tree fresh验证，输出trial report和脱敏索引，再普通提交。失败修复后新RC重新全套；纯metadata提交若需继承只能有主代理明确review过的source equivalence seal且不改变运行/测试输入，不能自动抄PASS。未获完整fresh证据则报告`FAIL`或`INCOMPLETE`。

**报告closed字段:** `schema_version,kind=TrialAutomatedTestReport,profile=trial,status,execution_id,authority,bindings,host,started_at,finished_at,commands,inventory,results,coverage,skips,xfails,failures,artifacts,limitations,formal_gate1,gate5,production_authorized`。commands每项含argv/cwd/关键合成env allowlist/tool versions/start/end/exit/signal/timeout/stdout stderr/JUnit hash；results逐node含native identity/outcome/duration/report ref；coverage含79正反例/A–T20/RC02四层七矩阵及缺项；artifacts只路径/hash/尺寸/类型，不泄露secret/个人值。

**验收:** 完整fresh命令退出成功、native节点精确集合闭合、79/A–T/RC02有效断言覆盖、无核心skip、绑定前后稳定才允许trial PASS。正式Gate1不由此状态推导，Gate5/生产限制显式保留；runner本身不执行WU042真实来源、scheduler、业务GC、实际备份取回或破坏性故障。

## 最小工作量与依赖顺序

任务1主要成本是79逐条oracle阅读/映射，自动生成只有责任骨架；任务2只补七矩阵跨HTTP/browser和审计确认的retention缺口；任务3只写一个可测runner/聚合器，不建设通用CI平台。不重构现有fixtures、业务模块或所有E2E。共三次可独立review交付，依赖1→2→3，schema/runner的pure部分可在等待治理发布时只读准备，实施须等主代理发布并绑定。

最终fresh验证是主要机器耗时：此前完整后端分段累计约2.3小时，不能当本次时限/性能承诺；实际新全套按资源合同留足窗口。输入scope若不能在获批窗口内收口，保留INCOMPLETE，不降级到分段继承PASS。

共享runtime约束：主代理提供最终RC manifest、namespace/UID/tools资源证明和绝对scratch；现有runtime提供原生Python/Node/browser/age/logrotate与仅loopback测试能力。runner不控制host生命周期、不改systemd/Caddy、不读现网web.env。WU042后续消费`report.status + execution_id + bindings hash + artifact-index hash`，不消费人写“通过”描述；若041后runtime/test/config变化则更新RC并重验。

## 自审记录

已覆盖Owner trial口径、79正反例/oracle、A–T20、RC02四层七矩阵、K/M/N/T只补缺口、native结果集合、最终fresh全后端/全前端、no-route共享接口与formal边界。三个任务提供一致函数名/输入输出；没有生产API/UI样式变化或本轮执行承诺。实际治理新版本及native JS list flags在实施前根据发布文件和本地锁工具核验，不把未发布内容或未经运行的CLI写成事实。
