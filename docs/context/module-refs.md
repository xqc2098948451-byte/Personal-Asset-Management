# 模块补充路径

按根索引模块 ID 查阅历史证据与配套测试。部署范围以根索引 delivery 及发布记录为准。

## collection

- `backend/pam/market/gold_report_repair.py`
- `backend/pam/jobs/error_summary.py`
- `backend/pam/jobs/report_collection_schedule.py`
- `backend/tests/market/test_yield_runtime.py`
- `backend/pam/market/migrations/0038_chinabond_bank_guards.py`
- `backend/tests/market/test_chinabond_bank_profiles.py`
- `backend/pam/market/universe_store.py`
- `docs/superpowers/plans/2026-12-01-announcement-isolation.md`
- `backend/pam/jobs/capital_services.py`
- `backend/tests/unit/test_fund_return_parsers.py`
- `backend/pam/jobs/management/commands/inspect_history_archive.py`
- `docs/evidence/formal-fund-supplement-20261126.json`
- `docs/evidence/formal-dividend-backfill-20261126.json`
- `docs/evidence/formal-fund-archive-reuse-20261126.json`
- `docs/evidence/formal-qqqm-quarterly-comparison-20261126.json`
- `docs/evidence/formal-gold-annual-repair-20261129.json`
- `docs/evidence/formal-market-collection-20261126.json`
- `docs/evidence/fund-purchase-monitor-20261123.json`
- `backend/tests/market/test_batch2_collection.py`
- `backend/tests/market/test_batch2_nav.py`
- `backend/tests/collector/test_fund_live_collectors.py`
- `backend/tests/integration/test_market_retention_job.py`
- `backend/tests/api/test_history_archive.py`

## holdings

- `backend/tests/api/test_bond_purchase_lots.py`
- `frontend/src/features/commands/intent.ts`
- `backend/tests/database/test_fund_confirmation.py`
- `frontend/src/features/manual/manual-language.spec.ts`
- `frontend/src/features/manual/manual-components.spec.ts`
- `frontend/src/features/manual/entry-components.spec.ts`
- `frontend/tests/manual-confirmation.spec.ts`
- `docs/architecture/FUND-STATEMENT-RECONCILIATION.md`
- `backend/pam/accounts/statements/contracts.py`
- `backend/pam/accounts/statements/classifier.py`
- `backend/pam/accounts/statements/reconciler.py`
- `backend/pam/accounts/statements/parsers/efund_pdf.py`
- `frontend/src/features/manual/statements/StatementReconciliationDrawer.vue`

## finance

- `backend/pam/jobs/formal_inputs.py`
- `backend/pam/calculation/fund_summary.py`
- `backend/tests/calculation/test_rollover_recommendations.py`
- `backend/pam/market/formal_calendar_seed.py`
- `docs/research/backtests/runs/20261212-184551-round3_7-strategic-ranges-us-cap/report.md`
- `backend/tests/test_batch2_capital.py`
- `docs/research/backtests/runs/20261212-224749-round3_8-duration-ytm-tolerance/report.md`
- `backend/tests/calculation/test_portfolio_trial.py`
- `backend/pam/strategy/api.py`
- `backend/pam/calculation/adapters/capital_inputs.py`
- `backend/tests/unit/test_portfolio_trial.py`
- `backend/tests/api/test_strategy_versions.py`

## cash-and-liabilities

- `backend/tests/calculation/test_closure_inputs.py`
- `frontend/src/features/cash/cashflow-form.spec.ts`
- `frontend/src/features/cash/dca-deductions.spec.ts`
- `frontend/src/features/finance/financial-state.spec.ts`
- `backend/pam/calculation/cash_reconciliation.py`
- `backend/tests/calculation/test_cash_reconciliation.py`
- `frontend/src/features/cash/CashReconciliation.vue`
- `frontend/src/features/finance/RepaymentCoverage.vue`

## api-ui

- `frontend/src/router/router.spec.ts`
- `frontend/tests/fund-holding-display.spec.ts`
- `backend/pam/api/runtime_observation.py`
- `backend/pam/api/dca_deductions.py`
- `backend/pam/api/fund_collection_monitor.py`
- `docs/implementation/DISPLAY-SNAPSHOTS-20261111.md`
- `backend/pam/api/formal_collection_health.py`
- `frontend/src/features/read/FundAssetWorkspace.vue`
- `frontend/src/features/strategy/strategy.spec.ts`
- `frontend/src/features/mobile/update.spec.ts`
- `frontend/src/charts/echarts.ts`
- `frontend/src/features/mobile/update.ts`
- `backend/tests/api/test_portfolio_trial.py`
- `frontend/src/features/strategy/allocation.spec.ts`
- `backend/tests/api/test_formal_collection_health.py`
- `backend/tests/unit/test_collection_day_health.py`
- `backend/pam/api/fund_statements.py`
- `backend/tests/api/test_fund_statement_preview.py`
- `frontend/tests/statement-reconciliation.spec.ts`
- `backend/tests/api/test_cash_and_coverage_reconciliation.py`
- `frontend/tests/cash-reconciliation.spec.ts`
- `frontend/src/features/settings/problem-page.spec.ts`
- `frontend/src/features/settings/formal-operations.spec.ts`
- `frontend/src/features/market-references/market-references.spec.ts`
- `frontend/src/features/bonds/bond-portfolio-trial.spec.ts`
- `frontend/src/features/strategy/PlanSteps.vue`
- `frontend/src/features/strategy/trialPlan.ts`
- `frontend/tests/wealth-plan.spec.ts`
- `backend/pam/calculation/portfolio_scenarios.py`
- `backend/pam/calculation/fund_overlap.py`
- `backend/tests/calculation/test_bond_independent_verification.py`
- `backend/tests/unit/test_portfolio_scenarios.py`
- `backend/tests/api/test_portfolio_scenarios.py`
- `backend/tests/calculation/test_fund_overlap.py`
- `backend/tests/api/test_fund_overlap.py`
- `frontend/src/features/strategy/ScenarioComparison.vue`
- `frontend/src/features/equity/FundOverlapPanel.vue`
- `frontend/tests/stress-overlap.spec.ts`
- `docs/evidence/formal-account-admin-release-20261125.json`
- `frontend/src/runtime.spec.ts`
- `frontend/src/components/icons.spec.ts`
- `frontend/tests/strategy-layout.spec.ts`
- `frontend/src/features/history/history.spec.ts`
- `frontend/src/layouts/android-download.spec.ts`
- `backend/pam/api/system_monitor.py`
- `backend/pam/api/monitor_trace.py`
- `backend/pam/api/monitor_timeline.py`
- `frontend/src/features/settings/PipelineTopology.vue`
- `frontend/src/features/settings/MonitorTimeline.vue`
- `frontend/src/features/settings/RunTracePanel.vue`
- `frontend/src/charts/monitor-options.ts`
- `backend/tests/api/test_system_monitor_trace.py`
- `backend/tests/api/test_system_monitor_timeline.py`
- `frontend/src/features/settings/monitor-topology.spec.ts`
- `frontend/src/features/settings/monitor-timeline.spec.ts`
- `frontend/src/features/settings/run-trace.spec.ts`

## backup-runtime

- `backend/tests/integration/test_fund_disclosure_backup.py`
- `ops/tests/test_formal_units.py`
- `ops/server/formal/pam-formal-collection.slice`
- `ops/server/pam-trial-backup-check.timer.in`
- `backend/tests/unit/test_trial_backup_outcome.py`
- `backend/tests/integration/test_split_backup.py`
- `ops/tests/test_formal_daily_backup.py`
- `ops/server/formal_runtime_observer.py`
- `backend/tests/api/test_formal_runtime_observation.py`

## context-tooling

- `docs/superpowers/plans/2026-11-26-formal-market-collection.md`

## report-comparison

- `docs/evidence/nine-pages-v12-20261121.json`
- `docs/superpowers/plans/2026-11-22-dividend-archived-reports.md`
- `docs/evidence/dividend-archive-report-release-20261122.json`
- `docs/superpowers/plans/2026-11-22-official-fund-source-replay.md`
- `docs/superpowers/plans/2026-11-22-dividend-official-benchmarks.md`
- `docs/superpowers/plans/2026-11-22-dividend-annual-coverage-repair.md`
- `docs/evidence/monitor-evidence-20261122.md`

## dividend-operating-fee

- `docs/evidence/dividend-fee-release-20261115.json`
- `docs/evidence/dividend-fee-v3-release-20261115.json`
- `docs/evidence/dividend-fee-parser-release-20261117.json`
- `docs/evidence/dividend-fees-20261121.json`
- `docs/superpowers/plans/2026-11-22-dividend-archived-reports.md`
- `docs/evidence/dividend-archive-report-release-20261122.json`

## official-fund-comparison-evidence

- `docs/evidence/formal-qqqm-quarterly-comparison-20261126.json`
- `docs/evidence/formal-gold-annual-repair-20261129.json`
- `docs/evidence/formal-qqqm-automatic-repair-20261126.json`
- `docs/implementation/FUND-DATA-AUTOMATION-REPAIR-20261110.md`
