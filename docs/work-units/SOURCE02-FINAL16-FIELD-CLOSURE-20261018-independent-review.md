# Final16 独立来源评估审查

结论：**PASS，0 material findings，0 remaining material findings**。该结论确认本轮评估准确及新增 11 格满足正式来源准入条件；**assessment/source-delta accuracy PASS != coverage PASS**。SOURCE02 仍为 `NOT_PASS`，WU014 runtime、runtime tests、fresh code review、full backend 均为 `NOT_RUN`。

审查 candidate 为 `b8fa8bf0c618283201ccd270bbdde55bea5c849a`，base 为 `c13ccd3089ca6f7f126cbddc62466f69c47489ed`，branch 为 `wu014-final16-field-source-closure-20261018`。review-inputs manifest SHA256 为 `bb373b115dd2bead7efba4179b4ba6da490458d7576238fd4bece457a31bbcaf`。

已完整读取 Owner 原始要求 `C:/Users/xqc/.codex/attachments/a5d8101f-dfbb-4f60-94c3-a7ca955e08a3/已粘贴的文本.txt`，其 SHA256 为 `259d5b1608bf880bafa4933bbea401da449926717a33456750664f6d94cad276`。本审查仅使用本地文件、Git 对象和离线程序，没有网络访问、其他 695 格业务重研究或 90-host 重扫，没有修改核心文件、提交、push 或 merge。

| 检查项 | 独立核对结果 |
| --- | --- |
| Manifest / seal | 35 core、39 seal 的每个哈希均与工作文件及 candidate Git blob 相同。 |
| 原正式来源 | base 的 313 个正式 JSON entry 对象及 313 条正式 CSV 记录逐字段不变，无丢失 ID。 |
| 原覆盖单元 | 原 695 个 role cell 全部不变；canonical registry 与 role map 仅改本轮 11 个目标格。 |
| 冻结业务输入 | 79 行 CSV 字节不变；23 parents / 29 AVAILABLE / 48 TEMPORARY / 2 INELIGIBLE / 0 UNRESOLVED 保持。 |
| 矩阵复算 | 完整构建 79×9=711 格；正式来源并集为 706 格、74 个完整 exact shares、324 个 FORMAL_V1 entries。11 格增量与 5 格反集恰好覆盖原 16 格。 |
| 广发 actual JSON | 五个 retained automatic AX capture 均只有一条成功 JSON data row；URL fundcode、FUNDCODE、币种分别 exact match。FUNDSTATUS 均为“暂停申购”，BUYOPEN / FIXOPEN 均为 N。 |
| 广发 N/A | 沿用既有 normalized schema：五个限额为 `NOT_APPLICABLE_WHILE_FULLY_SUSPENDED`，金额为空；没有造 0 或正数上限。021778 通过 FUNDCODE/FUNDNAME 绑定人民币 F，未把 INTERNALTYPE=D 当新业务裁决。 |
| 广发 locator | 三个人民币代码的 product joins 与 Git base 的已有 deterministic URL bindings 一致；复用已有公开 queryFundByGFFundcode recipe 的 exact-code 参数。006479 产品页不作为状态来源。 |
| 国泰 017030 | exact 017030 heading 下的“直销机构”实际表格包含国泰基金管理有限公司电子交易平台及直销柜台，位于“代销机构”之前；不是空栏目、其他份额或 Owner 截图晋升。 |
| 日期 / 哈希 | `business_effective_date=null` 明示来源未知；冻结生效日、retrieved_at、NAVDATE、未声明时区的 memtime 分离。AX 文件 SHA256 与证据、receipt、registry 一致，`body_sha256=null` 且 `hash_scope=...NOT_HTTP_WIRE_BODY`。 |
| Owner provenance | 冻结 Owner 决策及引用不变；国泰 normalized provenance / decision authority 保留原 Owner 值，新增自动来源只作独立附加证据。 |
| 华泰柏瑞 / 宝盈 | 当前自动方法没有 PDF 正文或目标代码、金额及 scope 文本，5 格仍非正式；保留已接受的 5 CNY / 10 CNY inclusive 业务语义。PARTIAL scope 不是失败原因。 |
| 最小请求 / 安全 | 6 HTTP / 9 browser 顶层导航 / 2 web.open，均为指定或已有 deterministic exact URL。HTTP verify=True、redirect/retry=0、公开 DNS/peer 校验、bounded body；没有金融登录、账户 cookie/token 或安全绕过。浏览器未暴露的 transport / 子请求数保持 unknown。 |
| 边界 | base diff 只涉及 final16 artifacts、其字节保存属性、canonical registry/role map；无 backend、.gpt-codex、SOURCE01/SOURCE03/NAV 或后续 WU 变更，无 runtime、scheduler 或 cleanup。 |
| 历史包 | 旧评估包作为 c13ccd3 历史证据保留，其旧 canonical SHA 通过 Git base 解引用；未将旧 verifier 对旧 canonical 的断言错误应用于新工作文件。 |

已独立运行 `SOURCE02-FINAL16-FIELD-CLOSURE-20261018-verify.py`，exit 0。拦截其唯一 deterministic `verification.json` 写入后，生成字节与原 sealed 文件完全相同，SHA256 为 `d2ba743f3b060b731019717f39b15aeff22ad87db5eaa46d1b4acdb924db546d`；没有写回核心文件。此外独立复算了 JSON/CSV 投影、正式 entry 对象、695 role cell、完整矩阵和精确反集。`git diff --check` 通过。

最初发现一处非 material 文案：报告把五个广发 API 泛称为普通 HTTP 405 后再浏览器取得。实际仅 000055、006480 两个 API 做过普通 HTTP 并返回 405，其余三条没有新增 HTTP 请求。候选 `32149d7` 到当前 `b8fa8bf` 仅修正 seal.py 该文案及派生 metadata。已检查精确 diff：34/35 core 不变，全部新 core/seal 哈希重新通过；该非 material 观察已修正，无未解决 material finding。

仅剩缺口如下，其正式原因是未取得可解析的自动官方正文：

| share_code | field_group | official URL | technical result | exact missing reason |
| --- | --- | --- | --- | --- |
| 019524 | PURCHASE_LIMIT | https://www.huatai-pb.com/upload/pdf/1789981500303-410-1l1g2i32nj2cm.pdf | HTTP_NO_RESPONSE_RemoteProtocolError; browser PDF AX root only; web.open inaccessible | 无自动 PDF 正文或 target-code/amount/scope text；PARTIAL scope 非 blocker。 |
| 019525 | PURCHASE_LIMIT | https://www.huatai-pb.com/upload/pdf/1789981500303-410-1l1g2i32nj2cm.pdf | HTTP_NO_RESPONSE_RemoteProtocolError; browser PDF AX root only; web.open inaccessible | 无自动 PDF 正文或 target-code/amount/scope text；PARTIAL scope 非 blocker。 |
| 022664 | PURCHASE_LIMIT | https://www.huatai-pb.com/upload/pdf/1789981500303-410-1l1g2i32nj2cm.pdf | HTTP_NO_RESPONSE_RemoteProtocolError; browser PDF AX root only; web.open inaccessible | 无自动 PDF 正文或 target-code/amount/scope text；PARTIAL scope 非 blocker。 |
| 019736 | PURCHASE_LIMIT | http://www.byfunds.com/2026/wsnotice/20260924/86ef8dc72fc44fc1b4966c76acdaf383.pdf | HTTP_403; browser PDF AX root only; web.open inaccessible | 无自动 PDF 正文或 target-code/amount/scope text；PARTIAL scope 非 blocker。 |
| 019737 | PURCHASE_LIMIT | http://www.byfunds.com/2026/wsnotice/20260924/86ef8dc72fc44fc1b4966c76acdaf383.pdf | HTTP_403; browser PDF AX root only; web.open inaccessible | 无自动 PDF 正文或 target-code/amount/scope text；PARTIAL scope 非 blocker。 |

限制：这是对指定 candidate 的离线来源增量审查，不重新请求网站。浏览器证据保留 URL、公开 recipe、时间和真实 AX 捕获字节，但工具未暴露 HTTP wire body、HTTP status、DNS/TLS 或子请求数；这些字段没有补造。继承的 Owner 元数据合同明确允许 `body/rendered-artifact hash`，因此该准确声明的 AX 哈希满足此合同。web.open 失败仅保留本地日期，未声称精确请求时间或成功抓取。剩余 5 格使覆盖门继续失败，Owner PDF 不能替代本轮缺失的自动取得证明。
