# SOURCE02 Owner-default Phase A candidate — fresh review input

`CANDIDATE / NOT PUBLISHED / THREE INDEPENDENT REVIEWS PENDING`。作者机械检查不构成独立治理审查或source closure PASS。正式manifest未改，未commit/push/merge。

Repository `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`；branch `wu014-close-source02-owner-default-direct-sales-20261019`；base `2604d623a891ff062008b7572c6c2a6f05c8cca3`；main参考 `f8755c497314995171a86ea1c009ebcef819b83c`。父执行者已做Git网络/无漂移核验，本作者无网络请求。Owner 2026-10-19完整指令SHA256 `4f2163dc868485cef87e081a334e1cec2cdecd9ece5c0edfa80a9daaf2e19d22`。

## 真实冲突与最小决定

base的ProductV5/BCR004门槛要求EID711/711、source后STOP；ArchitectureV16/ACR015和MD09、PlanV13/IPCR012、WU014、LOCAL_ACCEPTANCE_PLAN同样要求。base实际accepted EID只有690格，21gap均为DIRECT_SALES_ELIGIBILITY。Owner现明确停止继续寻找该字段的official来源；只给精确21code标明的Owner默认，并在新SOURCE02 closure review PASS后本轮直接完成WU014 runtime候选。

新BCR005/ACR016/IPCR013前瞻覆盖以上两个冲突。旧BCR001..004、ACR/IPCR历史及旧manifest/review/artifact/hash/provenance不改。仅本轮direct-sales字段证据要求和关联gate/执行停止点变化，不把Owner政策改写成EID事实。

## 政策必须保持的精确语义

- policy_id `OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1`，version `V1`，effective `2026-10-19`。
- 仅21code：`003718,003722,012860,012861,012871,016452,016453,017028,017030,018966,018967,018968,018969,019736,019737,021000,021773,040047,040048,160213,161125`，只作用于DIRECT_SALES_ELIGIBILITY。
- 当前explicit official negative > explicit official positive > Owner default YES；不扩展至其他份额/字段，不将请求失败泛化成默认，不为未来可能反证继续搜索manager/第三方。
- Owner格保存YES、OWNER_POLICY_DEFAULT、policy id/version/date、owner_policy_provenance=true、official_source_claim=false、source_id=null/NOT_APPLICABLE、source=NOT_APPLICABLE_OWNER_POLICY_DEFAULT；无official URL/document/raw-body locator，不借EID身份页作该字段官方支持。
- 58个EID direct-sales格保持原official provenance；其他八组632格仍OFFICIAL_SOURCE_REQUIRED。九business组711=690EID+21Owner，不称official/EID711覆盖。
- `direct_sales_evidence_basis`与原availability `evidence_basis`分开；29可购48暂排2不合0未决及23parents/79shares不变。INELIGIBLE不因该字段Owner YES重分类，default不能覆盖purchase状态/限额/其他资格失败。
- EID主源、manager非生产及historical/corroboration/manual reference保持；NAV/WU013/SOURCE01不改；无新增数据source、安全或HTTP production授权。

## 精确正文清单及继承

ProductV6共10：2 changed /1 new /7 inherited：

- `docs/BUSINESS_BASELINE.md`：V6精确覆盖说明和§3.2政策例外；旧availability规则保留。
- `docs/REQUIREMENTS_TRACEABILITY.md`：仅EQ003要求行的证据例外、版本/引用；79ID不变。
- new `docs/changes/BCR-005-source02-owner-default-direct-sales.md`。

ArchitectureV17共41：4 changed /1 new /36 inherited：

- `docs/architecture/README.md`：当前V17覆盖说明。
- `docs/architecture/05-market-data-architecture.md`：MD02该fund-universe行、MD09该字段和632official/711business gate及本轮WU014候选边界。
- `docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md` / `.yaml`：V4目标metadata及SOURCE02证据policy，明确实际code inventory未变、未来路径仍PLANNED_NOT_IMPLEMENTED；不把治理作者时点计划当runtime完成。
- new `docs/architecture/changes/ACR-016-source02-owner-default-direct-sales.md`。

PlanV14共21：3 changed /1 new /17 inherited：

- `docs/implementation/README.md`：当前V14最小来源证据和执行边界。
- `docs/implementation/WORK_UNITS.md`：当前authority及WU014 policy/专项tests/closure后runtime授权与最终停止点；其他43WU段落精确保留。
- `docs/implementation/LOCAL_ACCEPTANCE_PLAN.md`：当前authority及SOURCE02新closure gate；其他checkpoint不改。
- new `docs/implementation/changes/IPCR-013-source02-owner-default-direct-sales.md`。

旧69frozen正文中60继承、9改动；新增3record，总72正文（9changed/3new/60inherited）。FrontendV3、PROJECT_GOVERNANCE、PRODUCT_BOUNDARIES、DAG、REQUIREMENT_MAPPING全部原blob继承。正式三个manifest仍发布旧本地V5/V16/V13，此候选不得提前标已发布。

## 作者机械证据及其限度

运行 `python docs/work-units/SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019-verify.py`，输出 `MECHANICAL_CHECKS_PASSED_NOT_INDEPENDENT_REVIEW`：

- 原69份frozen manifest/body blob mismatch=0；72candidate path/blob/content inventory及seal固定，canonical内容hash用LF不依赖CRLF checkout。
- 79稳定ID/顺序和唯一primary不变；44WU/100table=Mermaid边无环，其他43个WU正文不变。
- business CSV与`50a77fb7d42ba7a32cf25a04785de28b6cdc26d8`精确Git内容相同，23/79/29/48/2/0守恒。
- 21code集合与base accepted EID gaps精确一致；只该字段；base official690=八组632+direct58；旧accepted evidence不改。本检查只核对既有受审分区与新policy形状，不是重做source accuracy/closure review。
- machine schema/code map/实际paths/symbols、其他sources、安全budget/runtime树不变；内部links无新增缺陷、git diff-check通过；旧tracked work-unit evidence artifacts未改。父执行者明确维护的新包`docs/work-units/.gitattributes`精确保字节规则为单独Git metadata，记录其新blob/hash，排除72正文inventory。

`*-candidate-manifest.json`与`*-candidate-seal.json`固定正文inventory。三scope `*-candidate.md`提供逐path/class/blob表；`*-verification.json`保存机械证据。作者未填任何fresh review PASS；review/source gate均PENDING，publication NOT_PERFORMED。

## 必须的fresh review及下一步

父执行者限定stage上述12正文、本prefix的候选/机械输入及其明确设置的新包`.gitattributes`规则，普通commit固定exact Work。三个fresh reviewer须自行读取committed diff及base权限/历史，不把作者机械结果当结论：

1. Product：policy exact21、Owner非official、availability/direct-sales basis独立、业务29/48/2/0与其他产品要求未变、只EQ003例外，EID690 vs Owner21报告诚实。
2. Architecture/security/maintainability：policy provenance/无虚假URL、负证优先、normalized contracts/source-domain分离、canonical fundId/rnd、snapshot atomicity/partial/history/pins、机器actual/planned与未放宽安全/HTTP production、runtime后实际图reconcile要求。
3. Implementation/DAG：新gate为632official+79direct/711business、44/100/79不变、旧source后STOP被本轮授权精确覆盖，closure先审后runtime；WU014 targeted→fresh code review→最终fresh full后STOP，不WU016/020/下一WU、不scheduler/cleanup/push/merge。

全三类fresh PASS/0 material并绑定相同final Work/inventory后，才由父执行者安排metadata-only本地publication；三个正式manifest应为Product10/Architecture41/Plan21（72），继承行须同旧manifestblob，并引用base不可变manifest、独立receipt/hash，不引用publication自身/未来SHA，不改受审正文/候选作者时点PENDING。

治理publication不授SOURCE02 PASS。父执行者另生成690EID+21Owner closure artifacts并fresh独立closure review；满足mapping79/79、632/632 official required、79/79direct、711/711business、business守恒/当前用途及review后才source PASS。之后本轮无需再确认直接WU014 candidate。accepted artifacts程序输入、不业务代码手填79行；targeted/fresh code review/最终exact-tree fresh full通过才返回WU014_IMPLEMENTATION_COMPLETE_CANDIDATE，随后STOP并交Owner作集成决定，不push/merge。

当前机器图协议已在未冻结ACR016、machine V4 MD/YAML明确：V4冻结基图+固定路径 `WU014-IMPLEMENTATION-20261019-machine-reconciliation.{json,md}` exact-runtime actual overlay构成current map。overlay仅WU014真实差量，绑定已存在code commit/backend tree/基图blob/文件hash，fresh code-security-maintainability review同时审code+overlay、fresh full同tree；缺失或失配MACHINE_MAP_STALE，不宣称完整候选。不得事后无审查改受审基图/overlay，不扩source/job/部署授权。
