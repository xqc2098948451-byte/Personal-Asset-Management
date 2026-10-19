# Owner source-field formal admission policy — 2026-10-18

本附录属于现有 WU-014，不新建正式 WU。Owner 指令 SHA256：`95d79dc5a8acc0135e131196d6d2d312ca59fa81ff1d2387619d58ebf8e7aeab`。

正式准入单位为 source_id + field_group + exact scope + adapter recipe。官方来源当前通过普通 HTTP(S)、官方公开 PDF/JSON/XHR 或无登录 rendered DOM 自动取得目标字段，且字段语义、精确范围、业务日期（未知明确记录）、retrieved_at、parser/version、provenance 可验证，即可登记 FORMAL_V1；部分份额通过只登记实际 formal subset。

- FORMAL_SOURCE_IS_FIELD_SCOPED = YES
- CURRENT_AUTOMATED_FETCH_SUCCESS_REQUIRED = YES
- FIELD_SEMANTICS_VALIDATION_REQUIRED = YES
- EXPLICIT_PERMISSION_REQUIRED = NO
- FIXED_REFRESH_FREQUENCY_PROOF_REQUIRED = NO
- LONG_TERM_STABILITY_PROOF_REQUIRED = NO
- SCHEDULER_REQUIRED = NO
- EXPLICIT_CURRENT_PROHIBITION_FAILS_CLOSED = YES

一般条款不确定性只作信息字段，没有 explicit permission 不能自动拒绝。已明确发现且适用于当前获取/必要复制/私有用途的禁止仍 fail closed。保持 URL、时间、源业务日期、hash、normalized fields、parser/version 和 evidence refs 的必要留存；不引入无限期全站 raw archive。

读取 BCR-003、05-market-data-architecture MD-09、IPCR-010 和 WORK_UNITS WU-014 后，现有治理对当前用途、可验证出处、adapter 替换、fail-safe 与 scheduler 激活的区分足以支持本次解释。自动刷新“能力”由正常自动 recipe 和已有兼容合同证明，不要求已运行 scheduler、频率或长期稳定证明。因此采用 Owner decision/addendum，冻结正文和 manifest 均不修改。一般商业/公共用途与检索存储条款的适用不确定性保留为 UNRESOLVED_GENERAL_TERMS，不伪称 explicit licence 或法律结论。

9 个必需业务字段组另加共同 provenance/date/coverage metadata 合同。NAV 不进入 SOURCE02 gate，SOURCE01 与 NAV Owner scope（29 可用、23 CNY required、6 USD not required、0 gaps）继承不改。

业务事实保持 23 parents / 79 exact shares / 29 available / 48 temporary / 2 ineligible / 0 unresolved。Owner adjudication 保持原 provenance，截图不能单独变成正式自动 source。近期已验证自动 raw 可以复用；每条缺失路径只作最小当前验证，不测试多个周期。

Native continuity resume 读取现有 bootstrap revision0，返回 LOCAL_UNSYNCED_STATE；未伪造 Instruction/Result 或更改 .gpt-codex。本轮授权为 Owner 当前明确指令及现有冻结 WU 合同；不宣称机器治理已迁移或正式 WU COMPLETE。
