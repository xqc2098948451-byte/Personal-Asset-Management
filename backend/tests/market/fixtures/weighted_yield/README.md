# Official public closing-curve fixtures

The five `CYCC*-20261102.json` files retain unchanged anonymous public response
bytes from the ChinaMoney closing-curve page's `ClsYldCurvXml` POST endpoint.
Companion manifests retain each exact request URL and raw SHA-256. No cookies,
credentials, personal holdings or private amounts are included.

`metadata-20261102.json` retains the earlier public `ClsYldCurvCurvData` response
captured in `D:/Asset Manage/pam-curve-calendar-research-20261103`. Its
`data.interestRateDateCN` explicitly names 2026-11-02; `head.tstext` and `nowDate`
are observation/server times and are not the curve business date.

The curve response contains only `data.dataXml`, with an XML `xaxis` and indexed
`graph` values. It does **not** echo the curve ID, business date or yield-kind
labels. Provenance therefore remains `REQUEST_URL_NOT_RESPONSE_ECHO`, accompanied
by the official metadata date. The page labels tenor in years and yields in
percent. `CYCC84A` is local-government AAA; `CYCC84B` is AAA-minus and is excluded.

Only `maturityYield=1&currentYield=&futureYield=` selects the single YTM graph.
An initial inspection using `currentYield=0&futureYield=0` returned three graphs;
the parser rejects such request bindings. Six total bounded public inspection
requests were authorized; no background collector or runtime job was activated.

The complete retained 40-point sample computes to fraction `0.01362847`
(percent `1.362847`) with UDR-015's fixed two-stage weights. This validates the
source format and local calculation. It is not source admission, production
publication, runtime acceptance, or evidence of any later business date.
