# SOURCE-05 isolated sensitive-trigger diagnostics

Scope: assessment/probe only. This directory is outside the backend runtime and
is not imported by the application. It does not implement WU-017, a production
schema, BodyStore admission, a collector, or a scheduler.

The user-approved wave3 task requires identifying the conservative detector's
trigger without retaining raw JSON. `sensitive_diagnostics.py` preserves the
wave2 detector's 19 field-name alternatives and six value-pattern families,
including case folding, Unicode behavior, leftmost regex matching, JSON member
order and short-circuit traversal. It reports only the first trigger. Occurrence
count 1 is not a claim about total occurrences in the response.

Output is closed metadata: fixed rule/category/type enums, coarse subject-length
bucket, depth, first-trigger coverage, and HMAC-SHA256 of a typed normalized path.
Array offsets become wildcards. A fresh 32-byte secret is generated in memory for
each invocation; neither key nor plaintext path, member name, matched substring,
value, response segment, or upstream exception text is returned or written.
HMACs are not cross-run identifiers. No entropy-based detector is added.

Strict UTF-8 JSON parsing rejects duplicate members, non-finite literals,
non-object roots and nesting beyond 32. Complete bytes, strict JSON MIME, and the
2 MiB limit are prerequisites to scanning. Failures have closed local reasons.
Before every actually visited regex subject, v2 enforces at most 2,048 characters
and a cumulative sum of squared subject lengths (empty subjects cost 1) of at
most 8,388,608. This is a structural work bound, not a hard wall-clock duration
claim. Budget exhaustion returns sensitive UNKNOWN / `SCAN_BUDGET_EXCEEDED` and
never falls through to an unbounded legacy scan in the reviewed runner. Earlier
short-circuit triggers remain valid even if an unvisited tail would exceed the
budget. Matching rules are unchanged for every subject actually scanned.
Every outcome retains `body_admission=False`, `body_retention=NOT_RETAINED`, and
`source_status=NOT_PASS`. A negative sensitive scan cannot bypass exact schema
validation or independent review.

Offline verification (synthetic data only):

```powershell
python -m unittest discover -s ops/source05_assessment -v
```

The tests cover every legacy rule, genuinely sensitive synthetic examples,
benign examples, preserved heuristic collisions, 1,200 deterministic equivalence
fixtures, short-circuit/leftmost behavior, HMAC isolation, redaction, and malformed
or bounded-input rejection. Synthetic benign collisions do not establish that
the old real-response trigger was a false positive. That response was not retained
and cannot be replayed to recover its trigger.

The initial exact tooling candidate `5dc3e6f` failed independent review with one
material finding: a valid long string caused quadratic work in the unchanged
legacy email heuristic; the old runner scanned it twice. The ordinary v2 repair
adds only fail-closed work limits and skips the second scan on any incomplete
diagnostic branch. The original candidate, FAIL receipt and external v1 runner
remain preserved. No detector acceptance rule is narrowed.

The next fixed one-opportunity external runner and copied transport must receive
their own exact-file independent review before live use. Existing wave2 files and
consumed opportunity markers remain immutable. The new runner may emit this
diagnostic metadata but has no raw-body persistence capability. Unknown schema,
unproven false-positive classification, and the required business semantics keep
SOURCE-05 NOT_PASS. No detector correction is part of this change.
