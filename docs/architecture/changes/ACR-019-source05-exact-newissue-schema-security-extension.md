# ACR-019 — SOURCE05 exact newIssue schema/security extension

Status: `CANDIDATE / NOT PUBLISHED`. Target: `ARCHITECTURE_BASELINE_V20`; published predecessor: V19. Base main: `afb0bd238e14b01ad6617cad643a9aa201e4bab2`. Date: 2026-10-22 (Asia/Shanghai).

Authority: Owner 明确授权本次 SECURITY GOVERNANCE + IMPLEMENTATION CANDIDATE，并接受精确 `$.newIssueBondList[].issuerAcct` 的 UNKNOWN role residual risk。依 GOV-02/GOV-07，本候选前瞻扩展 ACR-010 的 non-empty newIssue 禁止及单一 cash issuerAcct 例外；仅在本 candidate 分支实施，不构成治理 publication、SOURCE05 admission 或 main integration。历史 ACR-010、strict-v1、已发布 manifests 均不覆盖。配套 [IPCR-016](../../implementation/changes/IPCR-016-source05-strict-v2-minimal-candidate.md)。无 BCR；Product V7、Frontend V4、79 requirements、44 WU、100 direct DAG edges 不变。

## 证据与精确合同

2026-10-21 两个独立响应 SHA256 相同：`5e7a793fc2fc597e9159f1cf803eb05d1e7f84c782906b1d3b445b673bce3b9b`。cashBondList 230 行，与 v1 cash contract 无结构差异。newIssueBondList 2 OBJECT、55 exact field paths、110 field occurrences。

完整安全结构元数据在 2026-10-22 使用 quotationDate=2026-10-21 的已有观察中补齐，响应 SHA256 与上述历史响应相同；原始 metadata 文件 SHA256 `00f8644b6f076e8c2fe923eac04e1dffa3162dcc0b49b0dcaced552a432eacba`。冻结副本见 [SOURCE05-newissue-structural-metadata-20261021-v2.json](../../work-units/SOURCE05-newissue-structural-metadata-20261021-v2.json)。仅保存字段名/path/type/nullability/length/count 及证据身份，无字段值。旧 exact-name UNKNOWN 诊断保留其历史时点，不重写。

新增 `S05-REAL-OBSERVED-STRICT-v2`，保留 v1 resource 和 v1 行为。v2 cash/root 合同逐项继承 v1；只为 newIssue 数组添加 OBJECT item type、2-row 观察统计及 55 个 required fields。字段类型来自 metadata：32 NULL-only、21 STRING、2 INTEGER；无新增 optional、推测类型或嵌套。字符串上界逐字段取 observed max；不虚构最小长度。UNKNOWN_FIELD_POLICY=REJECT。空 newIssue 继续允许；2-row 合成样本允许。对象/数组 budget 继承 v1，不把观察行数当业务数量保证。

## K02 与完整扫描

v1 仅保留 `$.cashBondList[].issuerAcct`。v2 仅允许该路径及 `$.newIssueBondList[].issuerAcct`；两者必须是 STRING 且 ASCII fullmatch `^[A-Za-z][0-9]{10}$`，不 trim、不 normalize、不 secondary/URL/base64 decode。newIssue 观察为 NON_NULL、length 11/11、出现 2 次；role=UNKNOWN，风险状态=`USER_ACCEPTED_EXACT_FIELD_RESIDUAL_ROLE_RISK`。不得从同名字段推断 issuer/account/business role。

GLOBAL_K02_POLICY_CHANGED=NO；OTHER_K02_ALLOWED=NO。全部 cash/newIssue key/value 继续扫描；exact exception 不能 early success，其他 sensitive key/value 命中一律 REJECT。输出只含 closed security result，不回显字段值。禁止 issuerAcct 业务输出、identity、join 或 WU017 使用。

## 最小绑定与不可变历史

CHINABOND_ABC_0002 的 wire profile version 保持 1；唯一 validator binding 由 v1 前瞻切为 v2。已有 SOURCE05 raw MarketSource version 1 / validator v1 的不可变 spec 继续精确可验证。新 v2 使用 raw provenance source version 2，spec_kind 仍 RAW_EVIDENCE_V1；这是 validator binding 的必要身份版本化，不改变 model/table schema 或 lifecycle。不重写任何旧 source/evidence/intent；不得接受交叉拼接的 version/binding 或任意 source spec。adapter 只同步校验该精确 provenance 版本。

现有 migration 0017 的 insert guard 将 raw source version 写死为 1；不修改 0017，新增前向 `0018_source05_strict_v2_binding`，仅替换该 guard 的 source-version/validator predicate，精确允许 1/v1 与 2/v2。其余 trigger SQL、write authority、PREPARED/PUBLISHED/hold/close 转换、publication/pin 检查与所有既有记录保持原样；无 backfill。此项属于必要 validator binding 同步，不改变 intent lifecycle。迁移是 forward-only；本轮仅隔离 synthetic DB 应用，不部署到原 validation DB。

GenericOfficialSourceTransport、network implementation、SourceCoordinator、BodyStore、RawBodyWriteIntent lifecycle、retention/pins、models 与历史 migrations 不变。无 live 请求、原 validation DB 不参与测试。私有原始 evidence 的存储权限仍受现有独立 admission/生命周期约束；本轮不存真实响应。

## 业务隔离与退出门槛

ChinaBondABCAdapter 仍只投影 cashBondList；newIssue 不进入 row count、五类报价、universe、Observation 或 BondQuoteSnapshot。issuerAcct 不进入任何 DTO/repr/business identity。价格方向仍 client_buy_full_price←sellDirtyPrice / client_sell_full_price←buyDirtyPrice；raw_row_quote_date=NULL，quotationDate=REQUEST_CONTEXT_ONLY，raw_quote_time=SOURCE_OBSERVED_TIME_STRING_ONLY。不添加 quote timestamp、maturity date、YTM。

顺序：开发 minimal targeted → 一次完整 SOURCE05 targeted/security matrix → fresh independent security review → 无代码改动后一次 fresh full backend → candidate。任何 material finding 须先解决再 full；不以历史测试代替 fresh 结果。本轮不合并、不 push main、不发布 manifest。

成功仅为 STRICT_V2_STATUS=IMPLEMENTATION_COMPLETE_CANDIDATE；SOURCE05_STATUS=NOT_PASS，WU017_STATUS=NOT_IMPLEMENTED，PROJECT_PROGRESS=21/44。后续须 Owner 单独决定 strict-v2 integration/admission；不自动 live、WU017 或部署。
