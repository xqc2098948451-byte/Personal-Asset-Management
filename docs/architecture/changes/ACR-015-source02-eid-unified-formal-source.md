# ACR-015 — SOURCE02 CSRC EID 统一正式来源角色

Type: `ARCHITECTURE CHANGE / DOCS ONLY`。Candidate: `ARCHITECTURE_BASELINE_V16 / NOT PUBLISHED`；prior published V15。Starting Work `5f208c4e0b0378fa6bf72f52b783c8dab241803b`；Owner 2026-10-18 指令 SHA256 `4438395bccb3148061a16a346528b3fe8cf476fecbc590dcdcdc47e70dadfc8a`。与 [BCR-004](../../changes/BCR-004-source02-eid-unified-formal-source.md) / Product V5、[IPCR-012](../../implementation/changes/IPCR-012-source02-eid-unified-formal-source.md) / Plan V13 对齐；Frontend V3 不变。

## 精确替代与来源身份

仅替代 MD-02 的 fund metadata / manager direct-sales OTC universe 行、MD-09 基金来源职责，以及旧 ACR-013/014 与 machine V2 要求管理人网站证明当前直销并实施 ManagerDirectStatusAdapter 的 SOURCE02 部分。历史 change record 正文不改。业务仍要求管理人自身直销，来源承载平台统一为 `PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID`，`MANAGER_PRODUCTION_DEPENDENCY=NO`。

EID 中基金管理人依法披露的 exact-share 法律文件、公告、状态/限制信息，字段语义、时点及 exact scope 可验证时可作为正式来源。披露主体保留 `disclosure_issuer=fund manager`，平台保留 `CSRC_EID` / 路径类型 `CSRC_EID_DISCLOSURE`，不将平台当披露主体。未来 WU014 source adapter 可在已受审通用基础设施上解析 EID 实际可得路径，不再强制每管理人 adapter。CSRC 产品索引仍为已冻结官方 scope/discovery 输入；现有 WU013 NAV 和其他来源已准入合同不在本次改动范围。

稳定 identity 为 `eid_fund_id + exact share_code`，法律文件附官方 document/instance identity（如有）；canonical detail URL 只保留稳定 fundId，去除 rnd。identity map 的 EXACT / AMBIGUOUS / PARENT_ONLY / NOT_FOUND 分开，只有 EXACT 能证明 exact-share 字段。EID 页面结构/selector/URL/源字段保持在 adapter/normalization 边界内，不进入领域模型。

## 字段、版本与失败合同

本来源核验只计 WU014 九组711格，不把 NAV 纳入。每个 FORMAL_V1 source+field 绑定 source_id、eid_fund_id、share_code、field_group、eid_path_type、canonical_url、document_instance_id（如有）、document/effective date、parser recipe/version、normalized output、provenance、body hash及其真实scope、retrieved_at。官方原件与浏览器提取文本 hash 的语义不得混淆。法律关系须绑定文档日期/有效版本；manager-own-direct 不能由普通代销语句推定；purchase status 须覆盖最新有效公告链，purchase limit 须金额/币种/scope/effective date 可核验。一个原件支持多个确切代码时复用 raw 引用，不重复下载。

缺字段、访问失败、身份/语义/时点不明逐格记录，标 `EID_FIELD_NOT_AVAILABLE` 及具体 missing_reason / searched_eid_paths / latest_result；不以旧 manager、parent、历史已知业务值补入 EID-only coverage。Manager 历史 artifact/hash/provenance 不删不改，未来角色限 historical/corroboration/manual reference。未齐711/711和79/79完整及 fresh exact source review 前 SOURCE02 `NOT_PASS`；仅本治理审查 PASS 不关闭 source gate。

保留 BCR002 五分类/双basis及全部成功当前检查前提，已证明 N/A 按真实业务适用性处理；失败不等于 absence、不冒充无限制。未来 snapshot 仍 staged validation 后原子发布，partial/conflict/failure 保留最后 accepted complete 版本和原日期/pins/history；无 runtime 在本轮实施。

## 安全与维护边界

不改变 ACR014 已冻结 Linux transport / one-shot / TLS / SSRF / profile / budget / BodyStore / retention / source admission 安全合同；本角色变更不新增 HTTP production 授权，EID HTTP evidence 路径与 production profile admission 分开。未来 production 若需修改安全/profile 边界仍按相应精确治理办理。本轮 EID 研究遵沿用已证明纪律：串行、start-to-start≥5.1秒、可复用 raw 不重取、无金融登录/认证绕过/第三方源，不证明 hourly/daily/长期稳定性，也不激活 scheduler/cleanup。

Machine V3 仅对齐当前 SOURCE02 角色及未来 adapter inventory，明确所有未来路径仍 PLANNED_NOT_IMPLEMENTED；原实际代码 map / runtime trees 不变，历史时点盘点保留。部署前 exact integrated-main / actual Linux topology reconcile + fresh review/freeze 仍独立。

## 影响、审查、发布

Architecture V16 共40正文：README、05-market-data-architecture、machine MD/YAML 四份 changed，本 ACR 一份 new，其余35份 exact inherited。Product V5共9 / Plan V13共20，总69正文。44 WU / 100 DAG 边、79需求/primary、最终79份额及29/48/2/0、UI/策略/风险/其他WU不变。

必须对 exact candidate 进行 fresh Architecture/security/maintainability 独立 PASS / 0 material findings，并等待独立 Product 与 Implementation/DAG 同样通过后才 metadata-only 发布三个 manifests；review/Work/hash 不能用占位或旧review代替。本轮只实施治理与来源证据，最终停止于 EID coverage/source review 结论，不实施 WU014、不开始016/020，不 push/merge，不修改 `.gpt-codex/**`。
