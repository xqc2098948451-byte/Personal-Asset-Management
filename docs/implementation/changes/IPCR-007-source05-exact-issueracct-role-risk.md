# IPCR-007 — SOURCE-05 精确字段安全验证 Implementation Plan

> **For agentic workers:** 使用 superpowers:executing-plans 按任务原生执行；每项实施按 test-first，并以 fresh 独立安全复核作为集成前置。步骤勾选在仓库外执行账本记录，不改冻结计划正文。

**Goal:** 只实现 ACR-010 批准的 issuerAcct 精确残余角色风险验证，不建立 WU-017。

**Architecture:** 一个无网络/数据库/BodyStore/日志副作用的纯验证器，固定同一 v1 结构及全部 context，返回封闭安全结果。独立 schema 接受记录在精确安全 review 后形成；它不授予 BodyStore、transport 或 SOURCE 使用权限。

**Tech Stack:** 现有 Python3.13 / stdlib / pytest，使用已锁定 Windows Python3.13.16 环境，不新增依赖。

**Spec:** 已发布 [ACR-010](../../architecture/changes/ACR-010-source05-exact-issueracct-role-risk.md)、[UDR-009](../../decisions/UDR-009-source05-exact-issueracct-role-risk.md)。Authority: Product/Frontend V3、Architecture V11；starting main `b34a54fedf18a18a3b569247677f0f9d54e2023a`。本 Work 是 Plan V8 候选；fresh frozen diff/security review零实质→metadata-only publication→普通main集成后才写运行代码。

## Global Constraints

- 仅 exact `https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation` / `POST`；恰好七请求key，quotationDate为有效ASCII YYYY-MM-DD，traderCode严格字符串0002，另五字段为空字符串。无别名/query/扩张参数。
- 结构锚点为 `0aae0311b7a7ff1320f32e9758de3e6425e8afb6`，LF SHA256 `218d6dc8c15f628a97632ab01684b6bb55a2c8709e74a3fee767b978ef0ce09d`；仅提取 objects/arrays/scalars/unknown_field_policy，逐项相等证明、另固定资源digest。旧 NOT_ADMITTED 候选原样保留；同一v1接受后的标识 `S05-REAL-OBSERVED-STRICT-v1` 不是结构升级。
- 仅 `$.cashBondList[].issuerAcct` non-null STRING，全串ASCII `[A-Za-z][0-9]{10}`；按严格JSON首次解析的字符串检查，无trim/二次URL/base64解码/规范化。标记 `USER_ACCEPTED_EXACT_FIELD_RESIDUAL_ROLE_RISK`，正式角色仍UNKNOWN。
- 原19 key detectors及6 value patterns逐项保留；唯一例外是上述path的K02。其余key命中和全部值命中仍拒；不能遇到该字段提前接受，扫描完整已通过结构的响应。形状合规仍不是无敏感性证明。
- 2MiB、application/json且UTF8、重复key/非有限数/未知字段/类型/required/null/nesting/非空newIssue一律拒；array10000、depth32、nodes200000、scalar扫描完整预算不放宽，字符串最大长度按原 observed upper bound而非最低值。长度/预算拒不能当完整安全扫描。
- issuerAcct仅忽略的transport/schema字段，返回不得包含原始对象、行、值、未知字段名/path或business事实，不写normalized tables、不做identity/join/calculation/SOURCE06/provenance字段。
- 不改legacy quarantine/assessment/global detectors及旧测试、不触碰私有原件、不新增capture/transport/collector/SourceAdmission/迁移。SOURCE02独立NOT_PASS；scheduler/cleanup DISABLED、Release/Deployment NOT_PASSED、Gate8/9 UNCLAIMED。
- schema安全正例不自动schema/BodyStore/transport/SOURCE准入。Schema接受必须另有明确精确记录，引用资源、实现、tests与独立review。BodyStore仍NOT_ADMITTED，原件留ACR009隔离；SOURCE05所有其余前置及fresh review零实质后才017。

## Review Focus

| 输入/条件 | 必须行为及测试 |
| --- | --- |
| 合法JSON转义、Unicode数字、空白/换行、尾随垃圾 | 只首次JSON解码后ASCII全串形状通过，其余拒；不二次规范化 |
| bool冒充integer、错误date/请求值类型、resource篡改 | strict type/context/hash拒，不能透传caller admission/schema参数 |
| 未知key含秘密、后续行敏感值、另一Acct | 封闭错误无上游内容、全响应检测，其他K02仍拒 |
| 深嵌套/超大数组/2MiB/节点预算/duplicate/nonfinite | 有界拒，不泄露parser异常或堆栈中的上游值 |
| synthetic pass被误用生产或返回issuerAcct | 结果只安全门禁；无生产注册/存储/业务投影，准入单独metadata |

## Task 1 — 固定结构与纯安全门禁

**Files:** Create `backend/pam/market/source05_security.py`、`backend/pam/market/data/source05-shape-v1.json`；Test `backend/tests/collector/test_source05_security.py`。

**Interfaces:** `validate_source05_response(body: bytes, *, endpoint: str, method: str, request: dict, mime: str, schema_version: str) -> SecurityResult`；immutable result只有 `accepted: bool`、封闭 `reason: str`、固定 `risk_acceptance: str | None`。accepted只表示该context/结构/安全门禁，不是BodyStore/transport/SOURCE admission。调用者不能传入schema/resource/allowlist/admitted布尔覆盖门禁。

- [ ] 先写纯合成55字段正例以及所有反例；运行 `python -m pytest tests/collector/test_source05_security.py -q`，Expected: 缺少模块/接口失败，尚无实施。
- [ ] 提取锚点四个结构keys到固定资源并核对JSON逐项相等、canonical SHA256。实现context→strict MIME/full JSON→resource完整性/精确shape→全部key/value检测。error只有固定类别，issuerAcct形状与值detectors均检查。
- [ ] 反例至少wrong path/type/null/malformed/overlength/object/array、另Acct/unknown/另K02/sensitive values/schema expansion/其他机构endpoint/method、七key/五空值/日期/版本、bool/非有限/duplicates/depth/array/body/resource篡改及响应后部敏感值。测试结果无原件标量。
- [ ] 同命令 Expected: 全targeted PASS；旧quarantine/shape相关tests保持PASS，diff check。普通commit，固定精确Work与targeted日志/hash。

## Task 2 — 独立安全与独立 schema 接受

**Files:** 仅新 `docs/work-units/SOURCE05-exact-schema-security-admission-20261014.md/json`；仓库外审查回执与执行账本。原schema/旧证据不改。

**Interfaces:** 消费 Task1 exact Work/资源/测试/锚点。reviewer fresh完整检查scope、synthetic positives/negatives、旧K02未改、无business输出或storage/network；回执PASS/0 material才可写单独schema接受裁定。不得用Task1成功自动升级schema。

- [ ] fresh独立exact implementation/security review并复跑targeted；Expected: PASS/0 material，否则普通修复commit→targeted→fresh受影响review，不能继续准入。
- [ ] 核对同一v1锚点的四个keys相等、fields55/required55/NULL36/STRING17/INTEGER2和原长度/array/unknown政策，明确接受标识与scope，固定review/code/resource/tests hashes。仅结构与精确角色门禁受限接受；BodyStore/transport/SOURCE仍NOT_ADMITTED/NOT_PASS。
- [ ] 受审最终runtime tree做fresh完整backend `python -m pytest -q`；Expected: 全PASS/exit0，记录actual count/XML/log/hash。历史1740不作新回归。
- [ ] 普通commit并普通main集成/push；核对冻结manifest全blob、无其他runtime变动，remote/main一致。runtime变后测试先前证据不得冒称fresh；生产collector未实现，017仍NOT_IMPLEMENTED。

## 最小冻结与后续

仅README/WORK_UNITS（017和authority）/LOCAL_ACCEPTANCE_PLAN追加边界、新IPCR007，共15正文（3changed/1new/11inherited）；旧14正文全部字节保留于parent，43其他WU、44节点/73primary/100directedges不变。旧版本与旧措辞保留历史，新精确风险接受优先于IPCR006要求正式benign证明的这一项；无泛化安全豁免。

业务证据继续按Plan原criterion范围独立裁定；TIME_ONLY_UNZONED不造datetime。SOURCE02→014→016及SOURCE05→017只exact PASS且新独立review后，020仅全部013..019集成后；031..038formal Figma HOLD。Rollback普通R0停用验证入口，不重写原件/旧失败或撤销既有事实，不启用scheduler/cleanup。
