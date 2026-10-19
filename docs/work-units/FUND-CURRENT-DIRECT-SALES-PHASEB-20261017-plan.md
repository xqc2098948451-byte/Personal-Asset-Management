# Phase B Current Direct Sales 执行计划

**Goal:** 固定R5批准79行，逐码核验大陆个人的管理人自身直销资格、当前新增申购和限额；生成分桶/eligible/NAV-next/matrix R2，Fresh Review后回传。
**Architecture:** 身份只来自R5已批准CSV；按17 manager聚合获取官方当前状态。新raw按SHA保全，共享证据仅限明确列明覆盖代码。历史原件仅证明此前个人直销，不复用旧可购结果。结果四终态独立于业务资格/申购/限额子字段。
**Tech Stack:** Python标准库与已存在httpx/bs4/pypdf，CSV/JSON/Markdown/Git；不新增生产依赖。
**Spec:** FUND-CURRENT-DIRECT-SALES-PHASEB-20261017-instruction.txt。

## Constraints / Review Focus

- EXPECTED_MAIN=a949d88ca81d8994a033aa795a80c85876ac7181；R5=55b734b0d1f105f1319019bac2cf4b9f32a23b87。
- 唯一身份输入SHA=59cce712ce081ec05d696bd6f09e598f974c7e6bed238ea7b1ffb4ba3513baef，79唯一代码；4条legal-only配置禁止混入。
- 公开manager官方来源，无第三方/金融登录/OTP/账户cookie/token/CAPTCHA绕过/私有AppAPI。搜索仅导航（如使用另记，不作decision）。
- 有界直接请求总预算180、每manager最多20；全程串行，每host end→start至少5.2s，摩根共享root至少30.1s（继承更严格旧规则）。默认timeout22s、2MiB、TLS校验、公开DNS、trust_envFalse、新空cookie/no redirect/no retry；限额状态未知不等于无限额。
- 403/405/429/WAF等停止该host；技术失败只形成UNRESOLVED或另有完整官方证据路径。跳转只记录，复核公开官方目标后作为新literal请求。
- 限额正数仍可购，普通申购不借定投，A/C/币种/个人机构不借证；没有个人直销证明是UNRESOLVED不是INELIGIBLE。
- absence-rule必须9项前置+成功有界当前覆盖；不能只凭关键词无命中。证据不足时不用该规则。
- 只新增本轮artifact；matrix R2仅变DIRECT_SALES_ELIGIBILITY/PURCHASE_STATUS/PURCHASE_LIMIT，SHARE_CLASS_CURRENCY身份投影R5；其余组逐条保留。SOURCE01只离线exact-code join。
- 不实现NAV/费用/指数/FX adapter、scheduler/frontend，不升级SOURCE02；SOURCE02_STATUS=NOT_PASS。无push/merge。

## Tasks / Ledger

- [x] Task1: main/source/R5/input字节hash/PASS admission核验；沿已验证native不可用的同级隔离工作树方式，从R5建立指定分支。17 manager逐码inventory完成。
- [x] Task2: 按manager统一状态优先，保存实际当前请求和raw；必要的精确页面及公告有界补充，离线核验历史直销原件。
- [x] Task3: 79逐码decision重建、四桶/target/parent统计、eligible/NAV-next、SOURCE01 exactjoin及matrix/gaps R2。
- [ ] Task4: 离线来源/quote/枚举/守恒/时间/网络/矩阵未授权组不变核验，确定性重建和SHA冻结，fresh independent reviewer。
- [ ] Task5: 正式裁决/Owner回传、finalhash及本地提交；核验parent/blob/clean，不push/merge。

Pre-flight: capture输出的request_id/rawSHA供curated decisions引用；rebuild只读curated逐码判据生成结果。所有证据coverage必须显式列代码并匹配原件，不能由target_share_codes推actual coverage。
Ruling: 本轮CSV是仓库机器可读研究数据，不创建工作簿/公式/可视化，按既有标准库CSV格式保留leading-zero精确代码，不引入电子表格重排。PDF需核对表格布局时使用PDF skill离线提取与原页核查。

- Task2/3 complete: 76 source attempts，67 complete非WAF HTTP200，8 technical/preflight/HTTP失败，1未跟随redirect，retry0；SOURCE02业务PARTIAL。无search/第三方/金融登录；无新EID。
- 79逐码7available/23temporary/2ineligible/47unresolved；限额27resolved（含明确不适用）/52unresolved。正数cap共7，其中5条scope部分未闭合仍保留gap。
- 015518未沿用旧缺失记录，使用已保全R0086原始开放公告exact USD code和美元自身直销条款，另配当前015518暂停页。
- 原始PDF南方2025个人直销公告物理p2已渲染核对，三代码A/C/I明确；历史1000不当当前limit。汇添富当前原始暂停PDF逐列覆盖五代码。
- 离线语义/quote/rawhash/79守恒/target/parent/SOURCE01join/protected1092矩阵记录/旧非直销gap原字段核验PASS；五个误判负例被拒绝。确定性重建PASS。
- 即将冻结：root元数据UTF8/CRLF；新增evidence subtree -text；stage core.autocrlf=false并核对Git blob/checkout bytes。之后只追加review/owner return/final manifest，不改输入。
