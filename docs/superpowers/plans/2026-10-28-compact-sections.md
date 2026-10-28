# Compact page sections

Owner explicitly requested removal of each business page's decorative title/description block, and collapsible sections for the four system sections, six named risk sections and seven strategy groups. Keep refresh/query actions, all existing details, fields, values, drafts and confirmation protocols. Login is outside the business title-block scope.

Implementation uses native `details`/`summary`, initially closed and individually toggleable. Contents stay mounted, including disabled fieldsets and their labels; collapse must not reset draft state. No persistence preference or new dependencies. Keep load/error feedback outside closed sections. Preserve the current C style and wide-table scrolling.

Base: `019a417d3d56d2a50df199d53be0ee91f65e2578`; branch `ui-compact-sections-20261028`.

- Add focused browser tests, verify they fail on the existing build.
- Remove nine page title blocks while retaining their action bars.
- Wrap specified settings/risk sections and strategy fieldsets; keep fieldset semantics and a visible error indicator on a collapsed group with invalid fields. Correcting a field must not automatically close its group.
- Verify focused browser tests, related existing frontend tests, build/typecheck/lint and mobile layout. No full-suite or backend rerun.
- Independently review the change, commit/push candidate, update only the existing test entry's static root with rollback retained.
- Verify real settings/risk/strategy toggles and nine-page title removal, authentication and unchanged private data/backend/lifetime.
