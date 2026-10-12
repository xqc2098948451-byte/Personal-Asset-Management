# WU-010 supplemental review corrections

Work unit: WU-010. Branch: `wu-010-single-bond-quantlib`.
Starting reviewed HEAD: `d5888163e2b90aa83e6fafcab80c218eae2fb0b9`.
Original integrated adapter HEAD: `7906e9b38cff5313dd16f478d51fe975bada4d7d`.
Frozen scope: explicit conventions/cashflows, single-bond metrics and input identity;
no database, network, portfolio, API or frontend changes.

## Corrections and retained limitations

- ACT/ACT Bond needs contractual nominal reference periods. A date vector and
  yield-compounding frequency cannot establish those periods. For example, a
  6% semiannual short first coupon is `3 * 59 / 181`, and the long first coupon
  is `3 + 3 * 90 / 182`; the previously inferred 1.0 and 4.5 are incorrect.
  Inputs without the nominal periods now fail closed with
  `ACTUAL_ACTUAL_REFERENCE_PERIOD_MISSING`. Official YTM and confirmed dirty
  market value remain available; clean-only prices do not gain fabricated accrued
  interest. The cashflow adapter rejects the same unsupported contract.
  This input contract currently cannot represent nominal reference periods, so
  ACT/ACT Bond calculated accrual/yield/duration/DV01 remain unavailable.
- Eligibility at maturity follows the explicitly adjusted redemption payment
  date. Following can move payment beyond contractual maturity; Preceding can
  move it earlier. Excluding settlement-date flows also excludes the final
  payment on that date. Other settlement-flow and principal assertions remain.
- Cashflow aggregation uses the fixed Decimal context, including same-date
  coupon and principal aggregation, independently of ambient precision.
- `BondCalculationInput` requires a versioned `bond_instrument_revision`
  reference for conventions. Its canonical manifest/hash binds that revision;
  missing, wrong-kind and unversioned references are rejected.

Adapter identity: `WU010-1.0.1;QuantLib-1.43`.
Rollback uses an ordinary forward correction/revert and preserves the original
input manifests and official facts. Unsupported inputs stay unavailable; no
historical result is overwritten or silently recalculated.

## Verification evidence

Targeted regressions were observed failing before each correction (six cases,
then two input-identity/final-payment cases), and passing after implementation.
Independent review ran 24 single-bond vector cases and 395 calculation/risk cases:
PASS. Review also checked Following/Preceding and included/excluded settlement
flows against the actual final payment date. Numeric assertions were not relaxed;
the adapter-version assertion was advanced to the new identity.

Final full backend regression: `1145 passed in 1331.48s`, exit 0, using
the required worktree-local Python 3.13.16 runtime. The reviewed-runtime targeted
calculation/risk/entrypoint checks also passed: 398 cases in 71.12s.
The initial full run used Python 3.13.7 without the prescribed `.venv-current`
entrypoint runtime and ended with 3 environment failures / 1142 passes; that log
is retained. No version check or product assertion was relaxed to resolve it.
Integration still requires the final reviewed source fingerprints.

Final runtime: Windows AMD64, Python 3.13.16, locked QuantLib 1.43.
`_QuantLib.pyd` SHA-256:
`62229d89f195ccf4bcc549bfea1b36ff4d4678b039d95887c9d8ab8e12f995f3`.

The independent one-year zero-coupon formula is `P=100/1.05`,
`Dmod=1/1.05`, and
`DV01=(100/1.0499 - 100/1.0501)/2` per 100 face.
Measured absolute Windows errors under a 50-digit Decimal comparison in the
initial Python 3.13.7 environment (the locked QuantLib binary below is identical
in the final 3.13.16 environment):

| Metric | Absolute error | Existing test tolerance |
| --- | --- | --- |
| Calculated YTM | 4.4E-17 | 1E-10 |
| Modified duration | 8.095238095238095238095238095238095E-17 | 2E-9 |
| Symmetric DV01 | 1.0747091616753665458083133406649736E-14 | 2E-9 |

The tolerances cover the binary64 yield solve and symmetric price subtraction;
they are technical error bounds, not economic tolerances. The quoted price input
is bounded to 24 decimal places. Existing Linux evidence belongs to the original
adapter commit and is not a rerun of these corrections. No cross-platform equality
or full release Gate is claimed by this Windows validation.

UDR-004 is independently resolved on main. These corrections do not consume
retention settings or alter any frozen baseline. WU-011 can start only after this
reviewed correction is tested and integrated; source/release/deployment Gates
remain NOT RUN and server deployment remains NOT AUTHORIZED.
