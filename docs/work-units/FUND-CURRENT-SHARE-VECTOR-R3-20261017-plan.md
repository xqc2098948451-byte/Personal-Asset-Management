# FUND CURRENT SHARE VECTOR R3 研究执行计划

> 执行：本会话直接执行；最终使用全新独立 Reviewer。用户的有界执行指令优先于技能的另行选执行方式/审批步骤。

**Goal:** 仅补证R2审查的A/B/C与D/E，重建完整23-parent候选，执行独立完整性审查后回传。
**Architecture:** 从R2_SHA建立隔离分支，R2 artifact只读继承且保持REJECTED。新证据、请求记录、重建脚本和候选均以R3前缀追加，不能用旧79作为总数上限。
**Tech Stack:** Python313/httpx/bs4/pypdf、普通Git；只做研究artifact。
**Spec:** FUND-CURRENT-SHARE-VECTOR-R3-20261017-instruction.txt。

## 约束与判断

- 仅网络补证019736、017028、160213、018066/000055/008971日期、161130目标ETF；不重跑其他已闭合父基金网络检索。
- 官方EID和上述相关管理人站点；搜索引擎只定位官方URL，不以摘要作证据；无登录、私有API、绕过或并发抓取。
- 全部直销/申购/限额/NAV/费率工作NOT_PERFORMED；不改production、R2及历史治理；不push、merge。
- 请求串行，start-to-start>=5.2秒（EID要求>=5.1），初始有限请求预算80；挑战/403/429即停host，技术失败保留gap。
- 当前法律设类、代码存在、当前有效及历史日期分别证明；始终保留未决legal records，不从空结果/旧仅人民币发售推断当前不存在。
- 候选输出全23parent，其他20仅复用R2逐项已审证据并做必要离线回归。当前23/23身份足够与历史日期精度分开。
- 新证据和根部R3文件保留精确字节；不修改既有.gitattributes。新证据目录可新增本目录.gitattributes，根部R3文本统一CRLF并在stage时禁用autocrlf。

## Review Focus

- USD法律设置可能尚未激活；不能把历史赋码或旧暂不发售替代当前状态。
- 国泰单类没有额外搜索结果不等于positive completeness；需当前完整枚举或完整变更链。
- 三个日期上界不能用业务开放或公告送出日冒充精确创设日。
- LOF外壳不排除ETF联接关系；指数、目标ETF、benchmark分别记录。
- 4条extra legal records逐条分类；任何确认当前份额加入vector重算，不维持79假设。

## 执行任务

- [x] Task1: Git前置核验、从R2建立隔离工作树、保存原指令和计划。origin/main必须等于EXPECTED_MAIN；R2/源冻结commit必须存在。
- [x] Task2: 读取R2审查精确定位并只读复核相关官方raw，先修复D/E的证据定位，再依A/B/C缺口建立有限官方请求队列。
- [x] Task3: 串行官方补证，保存请求起止/status/redirect/retry/title/date/SHA256及raw/text。每批根据已观察目录/URL定向跟进，不做全站抓取。
- [x] Task4: 新建R3重建脚本，消费只读R2逐码身份及R3明确证据决策；输出所有指定CSV/JSON/MD、gap/precision/extra记录和evidence，全部实算统计。
- [x] Task5: 离线验证23parent、原78守恒、sentinel回归、日期语义、证据哈希、网络纪律、生产与R2零差异。冻结候选清单。
- [ ] Task6: Fresh Reviewer仅依据冻结包独立裁决PASS/CHANGES_REQUIRED/BLOCKED与PhaseB输入YES/NO，拒绝后不覆盖旧候选。追加最终回传、最终SHA并本地提交；提交后核验parent/blob/clean。PhaseB始终不执行。

## Ledger

- 初始化：native worktree工具因聊天cwd为父目录返回Not a git repository；使用已授权既有同级目录约定创建Git工作树。R2原工作树不变。
- 计划自审：用户23节与上述6任务逐项对应；仅研究脚本与数据校验，production测试/依赖安装不适用。模型判断不作为证据，Fresh Review为最终门槛。

- 研究完成：直接官方HTTP40次，失败2次，搜索定位10次；网络补证已停止。D三项1精确+2上界；E目标ETF159696已绑定。C通过140条官方目录记录与五版合同提出组合闭合，仍待Fresh Reviewer；A/B当前USD身份继续未决。

- 冻结前验证：重建输出重复生成字节一致；离线验证通过，R2的762文件未变；最小请求间隔5.200466秒。Task6独立审查进行中，当前所有闭合仅为候选。
