# Cash account details

The cash page shows each confirmed cash entry with its business category, account or storage description, amount, and planned use. The user can add an entry or edit exactly one existing entry from this section. The page does not show the global manual confirmation control or the separate manual confirmation date card. Confirmation dates remain available as row metadata and in the underlying record.

The account or storage description is one free-text field. Multiple entries of the same business category are allowed, and the overview sums every current entry by its latest category. Changing category creates a new immutable revision of the same entry; old revisions and captured historical runs keep their original classification. Planned use is available only for pending allocation cash. A save still uses the existing preview/commit and high-impact amount review workflow. Existing records without a description display “未提供”.

The new revision columns and the removal of the category uniqueness rule require a forward-only migration. Existing revision categories are backfilled from their immutable position identities. The database's insert guards and immutable triggers must survive the migration. Existing backup/restore behavior must include the new revision fields. Old captured valuation manifests must remain readable.
