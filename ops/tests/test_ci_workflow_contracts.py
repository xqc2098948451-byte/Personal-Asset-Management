"""Offline checks for the two product workflows. No YAML dependency required."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
BACKEND = (WORKFLOWS / "backend-contracts.yml").read_text(encoding="utf-8")
FRONTEND = (WORKFLOWS / "frontend-contracts.yml").read_text(encoding="utf-8")

# Original two pytest steps (6 + 34), followed by the three Wave 1 additions.
EXPECTED_TARGETS = """
tests/jobs/test_valuation_refresh.py::test_job_success_only_after_complete_publication_and_checkpoint_retry
tests/api/test_cashflow_commands.py::test_owner_csrf_cashflow_post_is_idempotent_and_read_only_method_rejects
tests/integration/test_split_backup.py::test_personal_archive_excludes_market_and_full_sqlite_but_preserves_frozen_rows
tests/database/test_postgresql_production.py
tests/release/test_release_runner.py::test_release_inventory_checks_both_postgresql_distributions
tests/unit/test_formal_settings.py
tests/calculation/test_portfolio_trial.py
tests/api/test_bond_trial.py
tests/unit/test_fund_return_parsers.py
tests/unit/test_advisory_fee_documents.py
tests/collector/test_fund_announcements.py
tests/collector/test_us_equity_reviewed.py
tests/market/test_purchase_monitor_v6.py
tests/market/test_purchase_monitor_v6_2.py
tests/market/test_purchase_monitor_v8.py
tests/unit/test_performance.py
tests/api/test_performance_and_export.py
tests/unit/test_portfolio_trial.py
tests/api/test_portfolio_trial.py
tests/unit/test_portfolio_scenarios.py
tests/api/test_portfolio_scenarios.py
tests/market/test_fund_portfolio_scope.py
tests/market/test_fund_portfolio_parsers.py
tests/market/test_fund_portfolio_collection_job.py
tests/calculation/test_fund_portfolio_projection.py
tests/api/test_fund_portfolio_overlap.py
tests/api/test_fund_statement_preview.py
tests/api/test_cash_and_coverage_reconciliation.py
tests/jobs/test_formal_runtime.py
tests/calculation/test_valuation.py::test_confirmed_zero_position_has_no_nav_dependency_when_scoped
tests/integration/test_archived_bond_capture.py
tests/database/test_financial_date_guard.py
tests/integration/test_calculation_closure.py::test_coverage_reads_last_bond_confirmation_available_on_valuation_date_and_replays_v1
tests/integration/test_calculation_closure.py::test_long_cash_ledger_captures_and_publishes_bounded_references
tests/api/test_financial_state.py::test_future_financial_date_is_rejected_but_future_repayments_are_allowed
tests/api/test_cashflow_commands.py::test_manual_simulation_requires_today_exact_receipt_and_replays_after_expiry
tests/unit/test_liabilities.py::test_future_unknown_budget_preserves_proven_earlier_payments
tests/api/test_display_snapshots.py::test_warm_public_variants_share_one_token_per_round
tests/integration/test_split_restore.py::test_legacy_personal_sessions_verify_then_clear_in_isolated_restore
tests/integration/test_trial_v2.py::test_daily_resumes_same_ready_pair_after_encryption_interruption
tests/market/test_purchase_monitor_v10.py
tests/market/test_purchase_monitor_wave_b.py
tests/accounts/test_dca_deduction.py::test_016452_t_plus_two_skips_market_holidays
tests/accounts/test_dca_deduction.py::test_016452_workday_deduction_forecasts_and_settles_on_exact_nav
tests/accounts/test_dca_deduction.py::test_binding_and_reversal_compare_expected_state
tests/accounts/test_dca_deduction.py::test_binding_requires_auth_and_csrf_and_lists_owner_accounts
tests/accounts/test_dca_deduction.py::test_binding_requires_purchase_terms_but_allows_unbinding
tests/accounts/test_dca_deduction.py::test_bound_cash_archive_is_blocked_until_unbound
tests/accounts/test_dca_deduction.py::test_bound_deduction_does_not_reconsume_legacy_natural_day
tests/accounts/test_dca_deduction.py::test_cadence_uses_natural_or_subscription_dates
tests/accounts/test_dca_deduction.py::test_cash_bridge_aligns_valuation_budget_and_forecast_after_monthly_deduction
tests/accounts/test_dca_deduction.py::test_cash_reconciliation_anchor
tests/accounts/test_dca_deduction.py::test_confirmed_deduction_serializes_nav_and_local_confirmation_dates
tests/accounts/test_dca_deduction.py::test_confirmed_fund_restrictions_skip_only_when_applicable
tests/accounts/test_dca_deduction.py::test_daily_cutoff_negative_balance_pending_conservation_and_reversal
tests/accounts/test_dca_deduction.py::test_dca_fallback_preserves_exact_fund_calendar
tests/accounts/test_dca_deduction.py::test_dca_fallback_requires_both_open_but_honors_a_known_closure
tests/accounts/test_dca_deduction.py::test_dca_fallback_uses_both_markets
tests/accounts/test_dca_deduction.py::test_explicit_gate_and_cutoff
tests/accounts/test_dca_deduction.py::test_formal_waits_for_review_then_replays_late_disclosure
tests/accounts/test_dca_deduction.py::test_forward_only_cutoff
tests/accounts/test_dca_deduction.py::test_legacy_deduction_settles_using_updated_terms_without_rewriting_original
tests/accounts/test_dca_deduction.py::test_linked_cash_transfers_keep_dca_deductions_until_balance_reconciliation
tests/accounts/test_dca_deduction.py::test_managed_investor_cannot_read_link_or_reverse_another_book
tests/accounts/test_dca_deduction.py::test_monitor_uncertainty_blocks_ungated_deduction
tests/accounts/test_dca_deduction.py::test_old_pending_deductions_remain_visible_with_their_reason
tests/accounts/test_dca_deduction.py::test_query_count_independent_of_record_count
tests/accounts/test_dca_deduction.py::test_settlement_rounds_net_purchase_units_half_up_to_hundredths
tests/accounts/test_dca_deduction.py::test_settlement_waits_for_open_day_confirmation_and_uses_application_nav
tests/accounts/test_dca_deduction.py::test_share_receipt_and_overlapping_monitor
tests/accounts/test_dca_deduction.py::test_valuation_conserves_assets_then_confirms_only_with_exact_nav
""".split()


class WorkflowContracts(unittest.TestCase):
    def test_shared_guards(self):
        for kind, workflow in (("Backend", BACKEND), ("Frontend", FRONTEND)):
            with self.subTest(kind=kind):
                self.assertTrue(workflow.startswith(f"name: {kind} product contracts\n"))
                self.assertIn("permissions:\n  contents: read\n", workflow)
                self.assertIn("persist-credentials: false", workflow)
                self.assertIn(
                    "concurrency:\n"
                    "  group: ${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}\n"
                    "  cancel-in-progress: ${{ github.event_name == 'pull_request' }}\n",
                    workflow,
                )
                self.assertEqual(workflow.count("cancel-in-progress:"), 1)
                actions = re.findall(r"^ +(?:- )?uses: +(\S+)", workflow, re.M)
                self.assertTrue(actions)
                for action in actions:
                    self.assertRegex(action, r"^[\w./-]+@[0-9a-f]{40}$")

    def test_matrix_coverage_and_headroom(self):
        # Match only folded target lists within the shard matrix.
        matrix = BACKEND.split("  shard:\n", 1)[1].split("    runs-on:", 1)[0]
        self.assertIn("fail-fast: false\n      matrix:\n        include:", matrix)
        rows = re.findall(
            r"^          - name: (\w+)\n"
            r"            needs_disk_headroom: (true|false)\n"
            r"            targets: >-\n"
            r"((?:              tests/\S+\n)+)", matrix, re.M,
        )
        self.assertCountEqual(
            [name for name, _, _ in rows],
            [
                "core_and_ops", "valuation_and_trials", "market_and_collectors",
                "portfolio_and_cash_api", "dca_deduction_a", "dca_deduction_b",
                "dca_deduction_c", "integration_and_backup",
            ],
        )
        self.assertCountEqual(
            [target for _, _, block in rows for target in block.split()], EXPECTED_TARGETS
        )
        heavy_shards = 0
        for name, disk, block in rows:
            with self.subTest(shard=name):
                heavy = set(re.findall(
                    r"/test_(trial_v2|split_restore|calculation_closure|display_snapshots)\.py::", block
                ))
                self.assertLessEqual(len(heavy), 1)
                heavy_shards += len(heavy)
                if re.search(r"/test_(split_backup|split_restore|trial_v2)\.py::", block):
                    self.assertEqual(disk, "true")
                if name == "core_and_ops":
                    self.assertTrue(set(EXPECTED_TARGETS[:6]).issubset(block.split()))
        self.assertEqual(heavy_shards, 4)
        self.assertIn("TARGETS: ${{ matrix.targets }}", BACKEND)
        self.assertIn('read -r -a targets <<< "$TARGETS"', BACKEND)
        self.assertIn('python -m pytest -q --durations=25 --durations-min=0.5 "${targets[@]}"', BACKEND)

    def test_ops_discovery_and_summary(self):
        ops = BACKEND.split("if: matrix.name == 'core_and_ops'\n", 1)[1].split("  contracts:", 1)[0]
        patterns = re.findall(
            r"^ +python -B -m unittest discover -s ops/tests -p (\S+) -q$", ops, re.M
        )
        self.assertCountEqual(patterns, [
            "test_quality_release.py", "test_release_baselines.py", "test_formal_units.py",
            "'test_formal*backup.py'", "test_pull_formal_backup.py", "test_release_android.py",
            "test_ci_workflow_contracts.py",
        ])
        self.assertIn("\n  contracts:\n    needs: shard\n    if: always()\n", BACKEND)
        self.assertIn("run: test \"${{ needs.shard.result }}\" = 'success'", BACKEND)

    def test_locked_install_and_disk_guard(self):
        self.assertIn("python-version: '3.13.16'", BACKEND)
        self.assertIn("astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951", BACKEND)
        self.assertIn("enable-cache: true", BACKEND)
        self.assertIn("cache-dependency-glob: 'backend/requirements*.lock'", BACKEND)
        self.assertIn("uv pip install --system --require-hashes -r backend/requirements-test.lock", BACKEND)
        self.assertIn("run: python -m pip check", BACKEND)
        self.assertEqual(BACKEND.count("sudo rm -rf"), 1)
        self.assertIn("""if: matrix.needs_disk_headroom
        run: |
          df -h /
          avail_gb="$(df -BG --output=avail / | tail -1 | tr -dc '0-9')"
          if [ "$avail_gb" -lt 35 ]; then
            sudo rm -rf /usr/share/dotnet /usr/local/lib/android /opt/ghc
          fi
          df -h /
""", BACKEND)

    def test_frontend_cache_and_smoke(self):
        self.assertIn("cache: 'npm'", FRONTEND)
        self.assertIn("cache-dependency-path: 'frontend/package-lock.json'", FRONTEND)
        self.assertNotIn("package-manager-cache: false", FRONTEND)
        install = FRONTEND.index("test \"$(npm --version)\" = '11.19.0'\n          npm ci\n")
        cache = FRONTEND.index("actions/cache@55cc8345863c7cc4c66a329aec7e433d2d1c52a9")
        self.assertLess(install, cache)
        self.assertIn("hashFiles('frontend/package-lock.json')", FRONTEND[cache:])
        path = "${{ runner.temp }}/ms-playwright"
        self.assertIn("path: " + path, FRONTEND[cache:])
        env = "\n        env:\n          PLAYWRIGHT_BROWSERS_PATH: " + path
        for op, command in (("==", "install-deps"), ("!=", "install --with-deps")):
            self.assertIn(
                f"if: steps.chromium.outputs.cache-hit {op} 'true'\n"
                f"        run: npx --no-install playwright {command} chromium" + env,
                FRONTEND[cache:],
            )
        self.assertIn("run: npm run test:e2e -- --project=app tests/smoke.spec.ts" + env, FRONTEND[cache:])
