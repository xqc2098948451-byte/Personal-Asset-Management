# Fresh Independent Accuracy Review — R2

**PASS，0 material findings。** 本结论验证修正版 EID-only 能力/缺口账本的准确性；SOURCE02 主 gate 继续 **NOT_PASS**。

受审不可变 source Work：`3be3295e89684e4f735b8c53638baee3308f45cf`。230 个封存输入与该 Work 字节一致，逐项 SHA256/bytes 无差异。review-inputs SHA256：`d06e7476d8d662b853c7c6c3e93f5732bd6cb27b290e260d93a6b6d2dbda9818`；网络 manifest SHA256：`0266940b745efa0391e5552170f65c53ede7982f75c4ea853e69efc9b6f25c59`。

Reviewer `/root/eid_accuracy_review` 未参与源材料或修复作者工作。R1 的 `CHANGES_REQUIRED` JSON/MD 原字节及 hash 保留；本报告独立绑定新 Work，未覆盖失败历史。

## 两个根因已修复

- **R1-F01：040046、014978 人民币直销资格。** 新输出均为 `CNY / ELIGIBLE / LEGAL_MANAGER_OWN_SUBSCRIPTION_CHANNEL`，不再套用外币排除。再次提取 EID `1580202` 完整物理 p62，人民币电子系统/直销申购与外币个人限制的原文范围清楚；原件 hash 与 R1 视觉核验页面相同。全量筛查无 CNY 被标为 FX 排除；003722/012871/040047/040048 的子范围歧义仍保留 missing。
- **R1-F02：019524 exact 身份与 class。** 新 `LEGAL_IDENTITY` 简称为 `…A`、`SHARE_CLASS=A`，transaction 两个派生 identity bridge 均为 A。实际 primary binding 为 EID R0066 HTML 明确的 `…A(019524)`，不是合并 NAV 标签；EID `1585867` 完整物理 p2 的 `019524=A /019525=C /022664=I` 表独立交叉支持。未从业务 freeze 抄值。

独立 normalized diff 恰为上述 4 个字段格；所有其他 legal normalized 值、全部 transaction normalized 值及 current_chain 不变。源文件 diff 未新增 raw 或网络请求，仅修正 scope/class 选择、parser 版本及回归检查。

## 独立验证

重新验证 522 个 unique proofs：389 PDF 引文、98 HTML 引文、35 JSON 引文；86 PDF 原件、207 物理页，hash 与原文匹配。对未变原件、法律版本和时间链，继承 R1 已完成的独立实质核验并再次确认新 Work hash；作者回归和 seal 仅作为辅助，不能代替原件语义判断。

独立重算 79×9=711 格，逐格核对 coverage 与 legal/transaction 输出、690 条 registry 值及完整 provenance：**690 formal /21 missing /58 complete shares /23 fundIds**。除 DIRECT 58/79 外，其余 8 组各 79/79，NAV 未入 gate。21 缺格全部为 DIRECT，其中 4 为已核原件未见字段，17 为语义/个人或 manager-own scope 未定；不宣称全 EID 平台不存在。

再次重建 42 个完整有界 FC 分页组、23 parent 当前链。保留并核对华泰柏瑞 A/C/I 合并 5 元、宝盈各类每日 10 元、万家直销合并 100 元与代销 10 元、建信 A/C 人民币直销 50 元及华夏 USD 原始 2025-11-24 暂停日期等语义。未来生效公告及年度日历不会覆盖截止 10 月 18 日的既有持续限制。

238 receipts =169 网络请求 +69 已验证复用；166 HTTP200 +3 官方同 host 302，3 静态 HTML 均解析为200。请求无重叠，最小 start interval 为 5.150264 秒，retry 0；85 次网络 PDF URL 唯一。未见第三方 source、金融登录或安全绕过，审查自身零网络。

16 项 Owner 审查范围全部完成，逐项证据见同名 JSON。2888 个旧 work-unit 历史 blob 不变；79 行业务事实维持 23 parents /29 available /48 temporary /2 ineligible /0 unresolved。未修改任何 source input、业务 freeze 或 runtime，未 commit/push/merge，未开始 WU016/WU020 或 scheduler/cleanup。

## 门槛与限制

`INDEPENDENT_ACCURACY_REVIEW=PASS` 只确认当前账本准确。由于 690/711、仅 58/79 完整，`CURRENT_SOURCE_USE_ADMITTED_FOR_V1=NOT_PASS`、`SOURCE02_STATUS=NOT_PASS`、`RESULT=SOURCE02_EID_UNIFIED_SOURCE_INCOMPLETE`；manager 历史不补格，不恢复 fallback。本次未证明长期可用性、刷新频率或 runtime 能力。
