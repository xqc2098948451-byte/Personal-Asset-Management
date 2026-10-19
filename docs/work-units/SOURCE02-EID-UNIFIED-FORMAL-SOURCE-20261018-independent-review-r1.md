# Fresh Independent Accuracy Review — R1

Result: **CHANGES_REQUIRED**。2 项 material findings，涉及 4 个 normalized 字段格。Reviewer `/root/eid_accuracy_review` 未参与源材料作者工作及此前数据审查。

受审 source Work：`1dea3041d25cb03df9cc76f0f6a8e73867751be3`；source base：`5f208c4e0b0378fa6bf72f52b783c8dab241803b`。

229 封存输入逐件 SHA256/bytes 重算无差异。review-inputs SHA256：`afb7093acb7739f0546737d0b58457f70f3b82b89de1ba74bae44d324c11e319`；request-manifest SHA256：`0266940b745efa0391e5552170f65c53ede7982f75c4ea853e69efc9b6f25c59`。

## 必须修正

1. **R1-F01 — 华安人民币份额套用外币排除。** `040046`、`014978` / fundId `3456` 的 `DIRECT_SALES_ELIGIBILITY` 错误输出 `currency=CNY / INELIGIBLE / EXPLICIT_PERSONAL_FX_DIRECT_EXCLUSION`。EID instance `1580202`，raw `d5e5a2859370494d135ee0f9bab59c0f6bf9b0200ebdb97dd5516112e19ca063`，物理 PDF p62（印刷 p61）分别规定人民币电子系统/直销申购及外币排除；“直销机构不开通个人投资者外币申购业务”不适用于人民币。完整页经独立文本提取与渲染视觉核验。`legal-extract.py:489` 对长段落做无币种限制的 negative 子串判断，使人民币 own 条款后的外币子句污染 CNY 判定。按币种及渠道范围修复并重建两个字段，保留 USD 子范围的 missing，不改业务 freeze。
2. **R1-F02 — 019524 合并 NAV 名称被解析成 C 类。** fundId `13177` 的 `LEGAL_IDENTITY` 输出简称 `…A/C`、`share_class=C`，`SHARE_CLASS` 也为 C。R0046 NAV raw `30b1053f7d77553d0fb39833d7d1b1488142cfcd26680b32aa6a40484506ac77` 的合并标签不能证明单一 class。EID instance `1585867` 的物理 p2（raw `77b02fecc88469410493e0885d61dcd3478480f46c39a0334f699b2869cb4c79`）明确按列对应 `019524=A / 019525=C / 022664=I`。代码 `legal-extract.py:207,272–273,312` 让 prior NAV 名称压过不带币种的 exact 法律表，并取尾 C。须用已封存 EID exact 表纠正名称/class及派生 identity bridge，禁止多 class 简称自动归入单一 class；不能从业务 freeze 抄值。

## 已完成的独立核验

独立重建 79×9=711 个唯一格：账面 690 formal、21 missing、58 完整 shares，23 fundIds；8 组各 79、DIRECT 58。registry/coverage/gaps 精确分区，NAV 不入门槛。这个算术结果不证明错误字段值准确。

独立递归检查 legal、transaction 与 identity 的 521 个 unique proofs：388 PDF 引文、97 HTML 引文、36 JSON 引文；86 PDF 原件、207 物理页。原文及 hash 均匹配，但字面匹配不足以发现上述语义错误。已完成 Owner 的 16 项检查，逐项结果及限制见同名 JSON。

独立重建 42 个完整有界 FC 分页组，复核 23 parent / 79 share 当前链。实读 EID 限额原件确认华泰柏瑞 A/C/I 合并 5 元、宝盈各类每日 10 元、万家直销合并 100 元与代销 10 元、建信 A/C 人民币直销 50 元；华夏 USD 原始起始日为 2025-11-24，并由后续 USD 继续暂停条款确认，未借 CNY 2026-08-10。

238 records = 169 network + 69 已验证复用；166 HTTP200 +3普通官方同 host 302，3 static HTML 均已解决。169 次请求无重叠，最小 start interval 5.150264 秒，retry 0；85 次网络 PDF canonical URL 唯一。正式证据均为 EID，未见第三方、金融登录或安全绕过，审查自身零网络。

旧 work-unit 2888 blobs（不含 .gitattributes）不变。79 行业务 CSV 在 businessfreeze/sourcebase/sourceWork 的 blob 均为 `3fb2e5a1b8a3c37f81d475b037b02770902be3ae`，仍为 23 parents /79 shares /29 available /48 temporary /2 ineligible /0 unresolved。作者 verifier 和 seal verify-inputs 均 PASS，不能覆盖本轮独立语义发现。

## 结论边界

SOURCE02 继续 `NOT_PASS`，本轮 review 不能关闭 gate。21 gaps 仅指已查有界路径，其中 4 为原件未见 direct 字段、17 为语义/个人或 manager-own scope 未定；不宣称全 EID 不存在。003722/012871 的 direct center 限制及 040047/040048 的电子/直销子范围歧义继续保守 missing 是正确处理。

只写本 R1 报告，未改受审 source 输入、业务 freeze 或 runtime，未联网、commit、push、merge。父 agent 在发现交付期间已开始后续修复；本报告落盘前用 git show 对不可变1dea304原229输入重新核验，当前checkout修复或新regression脚本均未作为受审 Work 的输入缺陷或已通过新证据。必须修复两个根因、重建并封存新 Work，再 fresh review；最终报告不得覆盖本 R1 失败证据。
