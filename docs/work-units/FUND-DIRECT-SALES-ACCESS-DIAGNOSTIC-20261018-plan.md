# Offline access-failure diagnostic

Authority: saved instruction; source R3 commit f9528b1909f5771b1e3a529dc217c7b5a53b1ac7.

1. Verify the 24-share set from R3 CSV's actual enum column `primary_unresolved_reason`. The similarly named `unresolved_reason` is narrative; record this schema mapping without modifying R3.
2. Obey the later strict no-network requirement: do not run the contradictory opening `git fetch`. Read local origin/main only and disclose that it is not a refreshed remote observation.
3. Read all saved request manifests, including Phase B initial/R2/R3 and earlier share-vector, manager-site and EID histories. Merge event pairs and deduplicate actual attempts by URL/method/start time. Keep exact-share/manager-wide source attempts separate from same-host transport counterevidence involving other products.
4. Diagnose saved error/status/header/body evidence. DNS address preflight rejection is not a resolver exception. HTTP403/405 retain their status class even if independent explicit WAF indicators exist. Do not infer timeout stage or local DNS configuration.
5. Generate request/share/host/manager tables and source hash manifest; preserve all upstream business artifacts.
6. Run offline semantic controls, conservation and hash checks; obtain a fresh independent reviewer with no network access.
7. Freeze final hashes and commit diagnostic artifacts only. No push, merge or changes to business status, eligible/NAV manifests or production.

This file records the initial plan; final completion is recorded separately to preserve the reviewed snapshot.
