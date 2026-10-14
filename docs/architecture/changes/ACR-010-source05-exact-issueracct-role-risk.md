# ACR-010 — SOURCE-05 issuerAcct 精确字段残余角色风险

Type: `ARCHITECTURE / SECURITY CHANGE / DOCS ONLY`。Authority: [UDR-009](../../decisions/UDR-009-source05-exact-issueracct-role-risk.md)及用户2026-10-14明确OPTION B批准。Starting main `6b88f1ff3bbb6604c34fddec688e9db114ee7fe1`；Product/Frontend V3、Architecture V10、Plan V7已发布。本候选形成Architecture V11，须fresh exact-SHA独立安全review零实质、metadata-only publication及普通main集成才生效。对应Plan须另行对齐；生效前不改运行代码。

## 原边界与唯一修正

ACR-007要求完整response字段逐一封存和安全证明；ACR-009允许一次private quarantine但只在真实benign证明后提出精确K02修正、保持全局K02。新决策仅允许以下已知字段以用户明确残余风险接受代替其正式角色定义这一项前置；不重写旧ACR/失败证据，不将未检出材料或匿名响应等同角色已证。

标记仅为 `USER_ACCEPTED_EXACT_FIELD_RESIDUAL_ROLE_RISK`。正式编码/账户类型/认证语义仍UNKNOWN。既有完整原件269317bytes、SHA256 `b58bd5aeb4023af46a54c8a97f9e0bb7b72a8d8de4139c9a9bcb854d8d571a07`，完整内容审查未检出实际禁止材料；218行/31公开主体组对应是单一体内的支持，不是跨周期稳定或形式安全保证。原文继续按ACR-009私有隔离，不新增capture机会。

## 不可扩张的绑定

| 维度 | 唯一允许值 |
| --- | --- |
| URL / method | `https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation` / `POST`，无query/redirect/其他URL别名 |
| 机构 | 请求 `traderCode` 为严格字符串 `0002`；请求筛选仍不代逐行银行业务语义证明 |
| 请求 | ACR-007七key恰好齐备：quotationDate、traderCode、bondFeature、bondNameAbbr、remTerm、sortInfoForFirstTab、sortInfoForSecondTab；日期为有效YYYY-MM-DD，其他固定值不改 |
| response结构 | 精确既有 `S05-REAL-OBSERVED-STRICT-v1-NOT-ADMITTED` 候选对应的同一v1结构；只在独立schema review接受该v1后用于生产schema门禁 |
| 原结构锚点 | `6b88f1ff3bbb6604c34fddec688e9db114ee7fe1:docs/work-units/SOURCE05-real-strict-schema-20261014-v1.json`；Git blob `0aae0311b7a7ff1320f32e9758de3e6425e8afb6`；LF bytes SHA256 `218d6dc8c15f628a97632ab01684b6bb55a2c8709e74a3fee767b978ef0ce09d` |
| JSON path / scalar | 仅 `$.cashBondList[].issuerAcct`，non-null STRING，无别名或额外nesting |
| 值 | JSON严格解析后的ASCII letter+10 ASCII digits，全串匹配 `^[A-Za-z][0-9]{10}$`；不trim/二次URL或base64解码/字符串规范化再接受 |
| future expansion | 未知field/type/null/对象/数组/非空newIssue/其他schema版本一律REJECT |

v1从NOT_ADMITTED候选到受审accepted结构只是独立准入状态转换，不能改objects/arrays/scalars/required/nullable/type/length/unknown政策或借此接受v2。旧候选文件不覆盖；新实施资源若只提取结构须逐项与锚点证明相同，并另固定hash。缺独立schema接受时，测试/评估正例只能证明精确字段角色门禁，不宣称生产可用。

## 检测与输出

仅所有绑定成立、完整严格MIME/JSON、结构通过后可对该path的K02字段角色命中记录受控例外。绑定不符走正常拒绝路径；任何其他K02字段、*Acct泛型豁免、global detector关停均禁止。全部其他敏感值规则继续检查所有值，包括issuerAcct；不因遇到该字段而跳过后续内容。issuerAcct内与形状不符的credential/token/私有材料必须拒绝；形状合规本身仍不代表形式无敏感证明。

生产响应上限2MiB、重复key/非有限数/深度和工作预算、TLS/全部DNS公网/实际peer/numeric-IP验证、无auth/cookies/proxy/redirect、timeout/host interval/opportunity预算全部继承。新纯schema/security validator不发网络请求、不写DB/BodyStore或日志、不注册quote collector/SourceAdmission、不生成业务事实。拒绝报告只封闭reason/category/固定安全metadata，不输出上游未知key/value/path。

issuerAcct仅是忽略的已验证transport/schema字段；结果不得返回其值或把它用于bond/issuer/account身份、展示、joins、SOURCE06、provenance业务字段或任何计算。后续真正业务投影必须明确排除该字段；本ACR不建立normalized业务表、交易能力或WU-017实现。

## 独立的实施与准入

治理及对应Plan均发布以后，实施同一v1结构/精确context/path/pattern与全敏感检测，使用纯合成结构和虚拟敏感值进行test-first。正例须通过该specific K02 field-role gate；至少反例覆盖wrong path/type/null/malformed/overlength/nested object/array/另一个Acct/unknown field/其他K02/敏感值/schema expansion/其他机构和endpoint，并涵盖method/七请求值/日期/版本变体。现有legacy K02/quarantine/diagnostic tests不得删除、改弱或把旧body重新登记为accepted。

fresh exact implementation/security review零实质才可接受该具体修正；严格schema接受仍是单独明确记录/审查，不由UDR009或治理publication自动授予。若改backend运行树，targeted→独立code/security review→fresh complete backend regression→普通integration，历史1740不继承。若只改独立ops工具，则跑完整相关工具/受影响安全测试；不得冒称backend新回归。

BodyStore admission仍需独立精确evidence-retention合同和validator review；本例外不移动旧quarantine、不授权raw留存生产机会或自动写入。Schema accepted不等于BodyStore/transport/SOURCE05 accepted。S05-SEC-ROLE仅在此治理和精确安全实现通过后受限闭合。

denominator/per100/currency/行业务date/request-date binding/curTimeStr事件/timezone/empty/no-quote/one-sided/suspension/stale/真实正常cycles/holiday仍按Plan接受证据；缺证REQUIRED_BLOCKING/TIME_ONLY_UNZONED，不合成日期或市场惯例。精确SOURCE05全部前置+fresh独立零实质review才WU017；五类/quote-driven universe/WU018通用富集、收益率区分、无六券白名单保持。SOURCE02 snapshot/availability/terms规则、Product/Frontend V3、44WU/DAG不变。

## 最小冻结与发布

仅architecture README、05-market-data、09-security三正文追加本精确边界，新增ACR010；V11共33正文（3changed/1new/29inherited）。UDR009是独立批准记录。V10及旧ACR/manifest保留immutable Git引用。Work不改manifest/DEVELOPMENT_STATUS、不含runtime；独立review后publication仅manifest/状态metadata、不再改受审正文，再普通集成及实时remote/frozen核验。对应IPCR单独提交/复核/发布。scheduler/cleanup DISABLED；SOURCE02/05 NOT_PASS、Release/Deployment NOT_PASSED、Gate8/Gate9 UNCLAIMED。
