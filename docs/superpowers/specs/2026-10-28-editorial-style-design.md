# Editorial C visual restyle

## Confirmed intent

Owner selected MagicPath C and clarified: the existing interface already exposes comprehensive information; keep that information and change only the style. This is the complete scope of this small visual change, implemented inline in an existing isolated worktree on its own branch.

Reference: MagicPath project `460823873311633409`, component `460823873307439104`, pinned revision `462822379790426112` (2026-10-19). Reference code is React; the product remains Vue 3.

## Approaches

- Unified minimal: blue-tinted surfaces and softer corners.
- Light glass B: gradients and translucent panels; less suited to dense records.
- Editorial minimal C: warm paper surfaces, dark text, fine borders and small corners. **Owner selected C.**

## Visual decisions

- Page `#f2f1ed`; navigation/header `#f7f6f2`; cards `#fbfaf7`.
- Heading `#17191d`; body `#363b42`; supporting text dark enough to read on warm surfaces.
- Borders `#d8d6cf` / `#e5e2dc`; blue accent `#2559ff`.
- Compact 3–5px corners, restrained shadows, tabular numeric typography, stronger metric hierarchy.
- Keep the existing navigation entries, card/section order, table columns, responsive information access and all disclosure controls.
- Distinguish risk, data, goal and operational badges with shape/border as well as existing semantic states. Unknown stays unknown; partial is visually distinct from healthy.
- Apply the same palette to login, forms, confirmation drawers/dialogs and chart presentation.
- Use installed Chinese-capable font fallbacks; no external font requests or dependency changes.

## Hard scope boundary

No Vue template text or structure changes. No API, route, calculations, authentication, state machine, status mapping, database, source, scheduler, expiry or access-control changes. Do not copy template figures, example trends, extra widgets, disabled actions or inferred metrics. All existing fields, caveats, dates, unknowns and confirmation steps remain.

## Verification and delivery

Compare all Vue script/template blocks to the base. Run existing relevant frontend display/interaction checks plus typecheck/build/lint. Inspect desktop and narrow layouts, wide tables, unknown/partial statuses and confirmation UI. No new tests mirroring CSS and no full backend rerun.

The existing WU040 test entry is the review destination. Deploy only the new static build after validation/review, retaining the prior static root for rollback; keep the backend release and its private data/configuration unchanged. No main merge, production deployment, new port or new paid resource.
