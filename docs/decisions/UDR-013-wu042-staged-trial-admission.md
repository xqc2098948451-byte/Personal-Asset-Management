# UDR-013 — WU042 分阶段试运行准入

日期：2026-10-29（Asia/Shanghai）  
状态：`OWNER_APPROVED / GOVERNANCE_CANDIDATE_NOT_PUBLISHED / IMPLEMENTATION_PENDING`

## 决定与生效范围

Owner 明确要求“现在先调整已经冻结wu42，然后按照新的方案进行执行。”该指令批准此前提出的分阶段非生产方案，并承接 [UDR-012](UDR-012-personal-backup-latest-market-data.md) 的个人备份与最新采集数据保留决定，无需再次确认同一范围。目标为 Product V12 / Architecture V26 / Plan V23，Frontend V4 不变；经精确独立审查、普通集成及 manifest 发布后前瞻生效，随后按受审执行清单实施。本文件不证明治理已发布、运行验收已通过或观察已开始。

新增 `NON_PRODUCTION_STAGED_TRIAL_V2`，替代 [UDR-011](UDR-011-one-month-nonproduction-trial.md) 中“WU042 全部 trial 验收完成后才能开始一个月”的条件。最低准入与独立审查通过后，可以开始一个月非生产观察；WU042 继续为 `IN_TRIAL_ACCEPTANCE_PENDING`，正式完成数保持 **40/44**。真实 G3 两个推进披露周期、完整 G4、完整 G6 与完整 G7 移入观察期执行，既未豁免，也不得预记 PASS。

## 起点、完成与到期

最低准入包括：按差异兼容性复用实际 G1/G2；真实本地加密及全新隔离目录恢复；正确的个人/最新采集资料分拆恢复；持续备份计划和容量就绪；可信监测；HTTPS 登录、会话、退出、CSRF、读写与重启持久化烟雾；共同资源上限、同一唯一停止执行器和日历月期限；精确 RC、操作清单、部署及集成的独立审查。具体证据合同见 [IPCR-022](../implementation/changes/IPCR-022-wu042-staged-trial.md) 与 [ACR-025](../architecture/changes/ACR-025-latest-market-staged-trial.md)。既有 `UNKNOWN/lease=STALE` 不得改称健康，须先诊断时间、采样与租约口径并验证修正。

仅在上述条件实际满足、受审版本真实进入运行时，一次性记录不可改写的 S；`review_at=expires_at=E=S 在 Asia/Shanghai 加一个日历月`，目标月无同日取月末，保留当地时刻并记录 UTC，跨度最多31天。治理、部署准备、调度启用或已有 G2 时间均不是 S。S 建立前原截止 **2026-11-04 09:10:56（Asia/Shanghai）** 继续有效；不能先延长旧期限等待准入。启动失败、停运、观测空洞如实记录，不重置 S 补足一个月。

仅当 WU042 剩余全部实际验收关闭、证据独立复核并普通集成后，才可记 `INTEGRATED_COMPLETE_TRIAL_PROFILE` 和41/44；若 E 时仍待完成，仍须停止全部试运行业务、报告并暂停，不自动续期。月末观察本身不完成 WU039/WU043/WU044，不授 formal Gate5、Owner Gate8、MMA-PREDEPLOY 或生产 Gate9。

## 数据保留决定的具体口径

- 个人事实、策略及版本、风险/历史、原件与更正链、必要审计和个人恢复点继续保存及备份；不因行情更新删除整份个人恢复点。
- 普通公开采集输入按精确语义 key 只保留、备份最新有效业务日/完整有效代。新数据须完整取得、校验通过、原子接受发布并有可验证的新备份，旧代在计算、读取、备份及其他有效引用安全排空后才能替换清理。失败、节假日、QDII 披露滞后、部分或冲突返回保留 last-good 与原日期；不是滚动24小时清空。
- 冻结个人输出、策略版本、日期、来源身份和紧凑校验摘要继续保留；不以历史 pin 默认永久保留全部普通旧行情。精确重算或趋势窗口输入确已不在时，诚实返回 `RECOMPUTE_UNAVAILABLE` / `NOT_EVALUATED`，不损坏旧报告、不补造输入。
- 当前有效身份、合同、日历等低频资料保留到兼容替代可用。既有不可变来源验证、失败审计和封存验收证据独立保留，不能借此把所有普通旧行情转存到“证据”目录逃避新政策。
- 必须实现安全逐 key 清理、引用释放和个人/市场分拆格式、组合恢复及缺市场包降级恢复。未知保护或外键阻断时保留并报告；不得直接 SQL 删库、关闭外键、改写个人历史或覆盖运行库。

## 证据与运行边界

WU041 已完成结论及 main `6ffe316ef77617c0eb3b604bd62f08414bfb5090` 的历史事实保留；完整受测 source `feeccbd05abd3bd9e07c94e6c157a025b12b6048` / execution `cf0ecafd-3cda-4e92-8cf0-0310c54c16d0` 是基底证据。按 Owner 明确要求不重复已完成全量套件；新差异做必要定向、安全、恢复与集成验证，并精确记录复用范围，不能称新 RC 已完整重测。

只沿用 tencent-pam 的 `/home/pamtest/pam-wu040`、`pamtest`（uid1006，无 sudo）、可信 HTTPS `110.42.240.113`、现 ACL、合成资产、已准入来源和500GB月套餐；无新增费用、来源、真实资产或关机。总1008MiB/单CPU100%，业务992MiB/99%与独立唯一停止执行器16MiB/1%；code/runtime≤4GiB、private≤2GiB、free≥10GiB，所有 monitor、备份和临时作业计入上限。精确操作授权不扩大为其他主机、生产、运行库覆盖恢复、自动 migration/VACUUM 或任意删除。旧规范、失败、STOP、Git 与 `.gpt-codex/**` 保留。
