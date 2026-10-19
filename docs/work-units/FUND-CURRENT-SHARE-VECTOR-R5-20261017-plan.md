# R5 Owner Activation Policy Adjudication 执行计划

**Goal:** 只按Owner已批准的运营份额政策重构23-parent输入，保持官方事实和历史拒绝，Fresh Review后回传；PhaseB不执行。
**Architecture:** R4事实对象原样保全为provenance；新schema将current operational vector与legal configuration分层。只有017028美元A/C由Owner政策排除，宝盈保留R4正面证据，绝不混用权威。
**Tech Stack:** Python标准库、UTF8/CRLF CSV/JSON/Markdown、Git；无新依赖及外部业务请求。
**Spec:** FUND-CURRENT-SHARE-VECTOR-R5-20261017-instruction.txt。
**执行方式:** 用户明确要求现在执行；本会话直接实施，唯一子代理为用户要求的fresh reviewer；不增加计划确认。

## Global Constraints

- EXPECTED_MAIN=a949d88ca81d8994a033aa795a80c85876ac7181；SOURCE_FREEZE=569150f908a87ea5266ef6c55e5691ea762ee65c；R4=22b05e223fa395e9cd45fad004c828881494f9d2。
- NEW_EXTERNAL_REQUESTS=0（新外部业务请求）；仅执行用户明示要求的Git fetch，不查官网、EID、搜索、NAV或PhaseB。
- 只新增R5 artifact及明确命名的两份activation policy artifact；所有旧文件、production、SOURCE01、adapter、scheduler、frontend、strategy不变。不push、不merge。
- 017028美元A/C exact code和activation/termination均NOT_PROVEN；Owner排除不等于官方inactive、nonexistence或termination。
- 其他22parent已接受事实不变；71 exact/8 upper bounds原样保留且逐条确认非阻断；既有五项回归必须通过。

## Review Focus

- 官方证据与Owner裁决混淆：统一schema中保留不同decision_authority和current_active状态，不将政策排除写成官方FALSE。
- 法律配置被丢弃或未知代码入PhaseB：四条额外法律配置均保存；input只来自精确active向量。
- 状态汇总被手填：总数、差集、parent分类由逐条集合统计；17/5/1/0只是待验证预期。
- 日期上界被改成exact或被当阻断：与R4逐字段比较并让Reviewer逐条重申。
- 审查前提前批准：冻结candidate保持PENDING和identity sufficient=NO；正式review和owner-return另行追加批准。

## Tasks / Ledger

- [x] Task1: fetch/main/source/R4/clean核验；原生worktree工具因父目录cwd返回Not a git repository，沿同一会话已采用的同级工作树fallback。R4及其935绑定文件+自身finalmanifest原样通过。
- [x] Task2: 新增Owner policy，构造一致schema的23parent/79已确认运营份额及4额外法律配置，输出PhaseB候选输入。
- [x] Task3: 离线校验R4历史不变、政策语义/字段、全表一致、精确input/日期/五项回归及zero new business network；重复重建验证确定性，冻结。
- [ ] Task4: fresh independent review，只新增审查凭据；按真实裁决追加正式Owner回传及最终hash。
- [ ] Task5: scoped staging/blob/checkout核验，本地提交并核验parent/clean/hash；不push、不merge。

Pre-flight: policy输出被rebuild与verify共同消费；确切枚举、provenance enum及readiness门禁在同一新schema固定，无任务接口冲突。
Ruling: 本轮是研究artifact和Owner建模裁决，不发布新产品基线；不安装生产依赖或运行无关runtime测试。用可重现离线语义/证据/范围校验覆盖风险。

- Task2/3 complete: offline verify PASS，确定性重建PASS；17/5/1/0、79条active、4条法律配置，未新增外部事实。
- 正式review后追加phase-b-input-admission.json绑定CSV、policy和review SHA，明确输入批准范围且PhaseB不执行；不改冻结PENDING候选。
- 旧R4的936绑定文件全部不变；生产代码不变；新root artifact采用UTF8/CRLF并以core.autocrlf=false暂存。
