# WU-014 actual machine reconciliation overlay

Frozen V4 base plus this exact overlay is the current-map contract under ACR-016.

Code Work: `b8a407f16fcfdd2f8b8681b27ac10c4ab464c261`; backend tree: `998b6d1b22a240606203785467cbb657ca7bfd43`.

This records actual code topology; review/full admission is read from matching receipts and is not self-granted by the overlay.

| Actual path | Role | Git blob |
|---|---|---|
| backend/pam/market/adapters/fund_universe.py | runtime | `02e2d14b5e6873ce903d0cccc5813e23ff0b4786` |
| backend/pam/market/data/source02-v1.json | data | `07741cb336b4231a659f02a642a14d360c5be908` |
| backend/pam/market/migrations/0011_fund_universe.py | migration | `db4bf0b58ffa4d761011de39437896a3cd8af2cd` |
| backend/pam/market/migrations/0012_fund_universe_guards.py | migration | `09f211cd17e7e505b466310e36d53dcb7171d582` |
| backend/pam/market/models.py | runtime | `d1269fb2f166ae25ea9ad3275837b78921926202` |
| backend/pam/market/retention.py | runtime | `7dca7f80d0b725fd924e0ef4b4dcae0e1eb72a8e` |
| backend/pam/market/universe.py | runtime | `60e48434922619ab886f1968340b296f4cc98c2c` |
| backend/pam/market/universe_store.py | runtime | `e9acf827839b0ae36b1f759c58819850b9844682` |
| backend/tests/collector/test_bond_contracts.py | test | `dccf1f6a6223ec516f80febf0a6270a765afbb79` |
| backend/tests/collector/test_fund_universe.py | test | `51da1ec6232b713cec48c87a54cd6c636e7943a7` |
| backend/tests/security/test_session.py | test | `a3774e0506dc64632b24959a5d909b2268d8e9f8` |

New market model/table declarations: FundUniverseSnapshot / market_funduniversesnapshot, FundUniverseMember / market_funduniversemember, FundUniverseArtifact / market_funduniverseartifact, FundUniversePublication / market_funduniversepublication, FundUniverseCurrent / market_funduniversecurrent, FundUniverseValidationWindow / market_funduniversevalidationwindow, FundUniverseValidationClosure / market_funduniversevalidationclosure.

Exact interfaces/lines, migration and test paths, source/Owner-policy contracts and per-file content hashes are in the JSON. Missing or mismatching base/blob/tree/receipt is MACHINE_MAP_STALE.

No WU016/WU020, scheduler, cleanup, HTTP source activation, push/merge or deployment admission.
