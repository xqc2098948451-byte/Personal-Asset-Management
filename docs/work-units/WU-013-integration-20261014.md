# WU-013 集成凭证

最终runtime候选 `8b157d9ab31af2b873a32ce25a3b86c105f0a425`，backend tree `15b4ba21ee7260d1870d905a291d528c32c15671`，新独立审查 PASS/0 material。回执 `D:/Asset Manage/continuation-evidence/independent-wu013-8b157d9-review-20261014.json` SHA256 `3f9d0c12e41d26dc872a03f10431f5879c3195fae463307ba857ea5244583583`。499 collector/session tests及18独立边界 probes通过；六基金12真原件、新旧日期/准确字段/metadata/admission及durable validation pins重新核验。

同精确runtime候选 fresh full backend：**1707 passed /0 failed /0 errors /0 skipped /exit0**，1420.92s。completion `wu013-full-8b157d9-20261014-completion.json`，log SHA256 `3568ef0904962c5a2d081746ffb1b87df1ca2084d73d438bcb903a8cfe5c71aa`。最终 seal `D:/Asset Manage/continuation-evidence/wu013-final-regression-seal-20261014.json` 实际验证JUnit与candidate/tree/review/log。此前两次FAIL审查与interrupted full保留，不继承或重写。

实现 exact A/CNY held-fund NAV、不可变C identity/admission、保留原business date与unit/cumulative差别、失败旧值STALE、calendar unknown不造fresh、A→B→A与收敛分支/中间更正保护、原子publication与validation/current/history pins。无已准入calendar，实际结果可有准确日期而CALENDAR_UNKNOWN/STALE；source checkpoint PASS不等于所有 freshness均FRESH。foundation NOT_VALIDATED attempt记录保持独立，不伪造Gate。

本publication仅docs，再main普通merge前后确认backend tree相同；无需对相同runtime重复full。scheduler/cleanup保持DISABLED，Release/Deployment/Gate8/Gate9未声称。WU014/SOURCE02未完成使WU016仍不可启动，WU020其他前置仍欠缺。
