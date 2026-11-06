# EID summary deployment compatibility

Owner authorized deployment and native collection every day at 10:00 Asia/Shanghai on 2026-11-06. The first scheduled slot is 2026-11-07T02:00:00Z. Windows remains on.

The sealed base runtime and its authorization records remain immutable. A forward bundle must load and validate the base `pam.config.trial_profile` before extending `pam.config.__path__` in every launcher, including the standard-library observer and isolated backup launcher. Its loader derives `RUNNING_RELEASE` from its own file; importing the overlay copy first binds the wrong authorization directory. The summary loader hook wraps that cached base loader without replacing seal validators.

Django command discovery also follows the sealed `AppConfig.path`. Preparation loads the manifest-bound `prepare_fund_product_summaries.py` explicitly and passes its `Command` instance to `call_command`, preserving the formal service and its lease/process-lock checks.

The summary seed follows the actual summary module directory; its canonical SHA remains checked. A regression test reproduces a sealed package resource loader with an overlay module path and rejects altered seed bytes.

Deployment must update all seven role pins, validate existing additive migrations and content types, preserve the original six definitions, and verify the seventh job and its future start anchor. A null scheduler cursor before the first slot means `start_at`, not an error. Read-only owner-API diagnostics use deferred transactions plus a SQL authorizer; production transaction settings remain unchanged.

The initial switch stopped under protection before task preparation; the next attempt prepared the native job and stopped at the observer storage preflight. Both STOP markers and failure receipts are retained. Controlled forward recovery requires the exact current marker hash/mtime, stopped actors, expired lease, immutable file hashes and schema checks. This note records the required fix, not a claim that service recovery has finished; the final receipt records that outcome separately.
