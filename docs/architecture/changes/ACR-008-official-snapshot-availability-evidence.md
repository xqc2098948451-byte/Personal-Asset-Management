# ACR-008 — 官方快照与可申购证据架构对齐

Type: `ARCHITECTURE CHANGE / DOCS ONLY`。Authority: 已发布 Product/Frontend V3 / BCR-002；用户2026-10-14明确授权最小对齐、fresh独立审查、零实质问题后普通发布。V8 immutable bodies/manifest留于本Work parent；V9生效以ARCHITECTURE_MANIFEST为准。

旧 ACR-005/MD-02 目录后开放世界完整性和仅当前正面资格规则，被 BCR-002 最新适用官方已发布快照与双 evidence_basis 规则覆盖。完整快照内目标基金/所需精确份额、class/currency/benchmark或feeder/target仍全部解决；记录官方来源、发布/版本日期、评估截止、发现方法、manifest版本。未来官方变化追加revision，旧accepted/history不变。

CURRENTLY_AVAILABLE / OFFICIAL_CURRENT_POSITIVE 与 CURRENTLY_AVAILABLE / NO_CURRENT_RESTRICTION_PUBLISHED 分开；后者严格执行BCR-002七前提及官方网站/法律文件范围：历史精确个人管理人自身直销+成功当前检查+无后来限制/冲突。DNS/TLS/WAF/文件不可访问/身份未决/文档冲突为UNRESOLVED。全面暂停在底层资格齐全时TEMPORARY_CURRENT_EXCLUSION；明示资格失败INELIGIBLE。历史单独、代销、缺负面或关键词未命中均不能充当成功完整检查。

manifest/DTO最低暴露exact identity/class/currency/benchmark/target/manager、manager-direct eligibility、current availability/evidence_basis、限制、evidence date、assessment cutoff、snapshot/version/coverage；同时保存last-positive日/current-check截止/checked-sources/current-positive布尔/absence-rule-used。UI按“官网当前已确认”与“官网未见限购/暂停公告”分别展示，不露内部SOURCE ID。失败或partial refresh不能替换accepted complete manifest；retention/current/previous/pins/history保护不变。

仅变更architecture README、DM-02、DB-02、API、MD-02/05、FE-03、testing与ADR-009，并新增本ACR：V9共31正文，8 changed/1 new/22 inherited。Product frozen正文、旧ACR、其他来源/security/retention/11报价字段、五类、44WU/73primary/100edges不改。SOURCE使用/recurring-use单独，用户决策非明示许可。Plan另经IPCR-005对齐SOURCE-02/WU-014/WU-016；全部治理发布后才重分类。

Work→精确frozen diff→fresh独立零实质review→metadata-only publication→普通main集成/remote验证。未获SOURCE-02 exact PASS+fresh独立零实质审查不实施014；014集成后016，各自targeted/code review/fresh full/backend/integration。不启用scheduler/cleanup，不宣称Release/Deployment/Gate8/Gate9；无runtime，本Work不跑backend full。
