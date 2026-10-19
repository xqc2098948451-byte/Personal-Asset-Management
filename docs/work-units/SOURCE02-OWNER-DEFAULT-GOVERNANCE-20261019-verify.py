"""Offline, read-only governance checks and deterministic candidate inventory.

Run before the governance Work commit. This writes review inputs only; it never
publishes a manifest, creates a review verdict, changes Git state or sends HTTP.
"""
from __future__ import annotations

import ast
from collections import Counter, deque
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/work-units'
PREFIX = 'SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019'
BASE = '2604d623a891ff062008b7572c6c2a6f05c8cca3'
MAIN = 'f8755c497314995171a86ea1c009ebcef819b83c'
AUTHORITY_SHA256 = '4f2163dc868485cef87e081a334e1cec2cdecd9ece5c0edfa80a9daaf2e19d22'
SCOPES = {
    'Product': ('docs/BASELINE_MANIFEST.md', 'PRODUCT_BASELINE_V6',
                'docs/changes/BCR-005-source02-owner-default-direct-sales.md'),
    'Architecture': ('docs/architecture/ARCHITECTURE_MANIFEST.md', 'ARCHITECTURE_BASELINE_V17',
                     'docs/architecture/changes/ACR-016-source02-owner-default-direct-sales.md'),
    'Implementation': ('docs/implementation/IMPLEMENTATION_MANIFEST.md', 'IMPLEMENTATION_PLAN_V14',
                       'docs/implementation/changes/IPCR-013-source02-owner-default-direct-sales.md'),
}
EXPECTED_CHANGED = {
    'docs/BUSINESS_BASELINE.md', 'docs/REQUIREMENTS_TRACEABILITY.md',
    'docs/architecture/README.md', 'docs/architecture/05-market-data-architecture.md',
    'docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.md',
    'docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml',
    'docs/implementation/README.md', 'docs/implementation/WORK_UNITS.md',
    'docs/implementation/LOCAL_ACCEPTANCE_PLAN.md',
}


def git(*args: str, data: bytes | None = None) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.safecrlf=false', *args], cwd=ROOT,
                                   input=data, stderr=subprocess.PIPE)


def prior(path: str) -> bytes:
    return git('show', BASE + ':' + path)


def content(path: str) -> str:
    return (ROOT / path).read_text(encoding='utf-8-sig')


def blob(path: str) -> str:
    return git('hash-object', '--path=' + path, path).decode().strip()


def unchanged(path: str) -> bool:
    # Respect repository checkout filters (Windows CRLF versus Git LF).
    return blob(path) == git('rev-parse', BASE + ':' + path).decode().strip()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def requirement_ids(text: str) -> list[str]:
    return re.findall(r'^\| ([A-Z]+(?:-[A-Z]+)?-\d{3}) \|', text, re.M)


def links_errors(path: str, text: str) -> set[tuple[str, str]]:
    errors = set()
    for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)', text):
        if re.match(r'^[a-z]+:', target, re.I):
            continue
        loc, _, fragment = unquote(target).partition('#')
        target_path = ((ROOT / path).parent / loc).resolve() if loc else ROOT / path
        if not target_path.is_file():
            errors.add((target, 'PATH_NOT_FOUND'))
        elif fragment and target_path.suffix == '.md':
            target_text = target_path.read_text(encoding='utf-8-sig')
            anchors = set(re.findall(r'<a\s+id="([^"]+)"', target_text))
            for heading in re.findall(r'^#+\s+(.+)$', target_text, re.M):
                anchors.add(re.sub(r'[^\w\-\s]', '', heading.lower()).replace(' ', '-'))
            if fragment not in anchors:
                errors.add((target, 'ANCHOR_NOT_FOUND'))
    return errors


def main() -> None:
    checks = {}
    inventory = []
    baseline_mismatches = []
    for scope, (manifest, version, new_record) in SCOPES.items():
        assert unchanged(manifest), 'PREMATURE_MANIFEST_CHANGE'
        rows = re.findall(r'^\| \[(docs/[^\]]+)\]\([^\n]+?\) \| `([0-9a-f]{40})` \| [A-Z]+ \|$',
                          prior(manifest).decode(), re.M)
        assert len(rows) == {'Product': 9, 'Architecture': 40, 'Implementation': 20}[scope]
        for path, recorded_blob in rows:
            base_blob = git('rev-parse', BASE + ':' + path).decode().strip()
            if base_blob != recorded_blob:
                baseline_mismatches.append(path)
            candidate_blob = blob(path)
            kind = 'CHANGED' if candidate_blob != recorded_blob else 'INHERITED'
            assert (kind == 'CHANGED') == (path in EXPECTED_CHANGED), path
            inventory.append(dict(scope=scope, baseline=version, path=path,
                                  prior_blob_sha=recorded_blob, candidate_blob_sha=candidate_blob,
                                  canonical_content_sha256=sha((ROOT / path).read_bytes().replace(b'\r\n', b'\n')), classification=kind))
        inventory.append(dict(scope=scope, baseline=version, path=new_record, prior_blob_sha=None,
                              candidate_blob_sha=blob(new_record),
                              canonical_content_sha256=sha((ROOT / new_record).read_bytes().replace(b'\r\n', b'\n')), classification='NEW'))
    assert not baseline_mismatches
    checks['prior_published_frozen_bodies'] = dict(count=69, blob_mismatches=0,
                                                  manifests_preserved_unpublished=True)
    assert Counter(x['classification'] for x in inventory) == {'CHANGED': 9, 'NEW': 3, 'INHERITED': 60}
    checks['candidate_frozen_bodies'] = dict(count=len(inventory),
        by_scope={s: dict(Counter(x['classification'] for x in inventory if x['scope'] == s)) for s in SCOPES})

    # DAG table and Mermaid are independent representations and must agree.
    dag_path = 'docs/implementation/DEPENDENCY_GRAPH.md'
    assert unchanged(dag_path)
    dag = content(dag_path)
    table = re.findall(r'^\| \[WU-(\d{3})\][^\n]+$', dag, re.M)
    assert len(table) == len(set(table)) == 44
    table_edges = set()
    for line in dag.splitlines():
        if re.match(r'^\| \[WU-\d{3}\]', line):
            cols = line.split('|')
            dest = re.search(r'WU-(\d{3})', cols[1])[1]
            table_edges.update((src, dest) for src in re.findall(r'WU-(\d{3})\]', cols[3]))
    mermaid_edges = set(re.findall(r'^\s+W(\d{3}) --> W(\d{3})\s*$', dag, re.M))
    assert len(table_edges) == len(mermaid_edges) == 100 and table_edges == mermaid_edges
    incoming = Counter(dest for _, dest in table_edges)
    queue = deque(n for n in table if not incoming[n]); ordered = []
    while queue:
        n = queue.popleft(); ordered.append(n)
        for src, dest in sorted(table_edges):
            if src == n:
                incoming[dest] -= 1
                if incoming[dest] == 0:
                    queue.append(dest)
    assert len(ordered) == 44
    checks['dag'] = dict(nodes=44, table_direct_edges=100, mermaid_direct_edges=100,
                         edge_sets_equal=True, acyclic=True, blob_unchanged=True)

    req = 'docs/REQUIREMENTS_TRACEABILITY.md'
    ids = requirement_ids(content(req))
    assert len(ids) == len(set(ids)) == 79 and ids == requirement_ids(prior(req).decode())
    mapping = 'docs/implementation/REQUIREMENT_MAPPING.md'
    assert unchanged(mapping)
    primary_rows = [line for line in content(mapping).splitlines()
                    if re.match(r'^\| [A-Z]+(?:-[A-Z]+)?-\d{3} \|', line)
                    and len(line.split('|')) >= 8]
    mapped = [line.split('|')[1].strip() for line in primary_rows]
    assert len(mapped) == len(set(mapped)) == 79 and set(ids) == set(mapped)
    for line in primary_rows:
        assert len(re.findall(r'\[WU-\d{3}\]', line.split('|')[3])) == 1
    checks['requirements'] = dict(stable_ids=79, unchanged_id_order=True, unique_primary_mappings=79,
                                  mapping_blob_unchanged=True)
    work = 'docs/implementation/WORK_UNITS.md'
    split = lambda text: {m[0]: m[1] for m in re.findall(
        r'<a id="wu-(\d{3})"></a>\n(.*?)(?=<a id="wu-\d{3}"></a>|\Z)', text, re.S)}
    old_wu, new_wu = split(prior(work).decode()), split(content(work))
    assert len(old_wu) == len(new_wu) == 44
    unchanged_wus = [n for n in old_wu if old_wu[n] == new_wu[n]]
    assert len(unchanged_wus) == 43 and set(old_wu) - set(unchanged_wus) == {'014'}
    checks['work_units'] = dict(total=44, changed_sections=['014'], other_sections_byte_equivalent=43)

    business_path = 'docs/work-units/FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv'
    assert unchanged(business_path)
    frozen_business = git('show', '50a77fb7d42ba7a32cf25a04785de28b6cdc26d8:' + business_path)
    assert frozen_business == prior(business_path)
    business = list(csv.DictReader(io.StringIO(frozen_business.decode('utf-8-sig'))))
    assert len(business) == 79 and len({r['share_code'] for r in business}) == 79
    assert len({r['parent_code'] for r in business}) == 23
    counts = Counter(r['eligibility'] for r in business)
    assert counts == {'CURRENTLY_AVAILABLE': 29, 'TEMPORARY_CURRENT_EXCLUSION': 48, 'INELIGIBLE': 2}
    checks['business_freeze'] = dict(parents=23, exact_shares=79, eligibility=dict(counts), unresolved=0,
                                    byte_identical_to_business_freeze=True, sha256=sha(frozen_business))

    # Actual inventories and security/budget contracts are unchanged in machine JSON.
    machine_path = 'docs/architecture/MACHINE-MAINTENANCE-ARCHITECTURE.yaml'
    m = json.loads(content(machine_path)); old_m = json.loads(prior(machine_path))
    schema = m['contract_schema']
    assert schema == old_m['contract_schema']
    assert set(schema['required_top_level_keys']) <= m.keys() <= set(schema['allowed_top_level_keys'])
    for key in m:
        if key not in {'metadata', 'sources', 'source_infrastructure'}:
            assert m[key] == old_m[key], key
    for a, b in zip(m['sources'], old_m['sources']):
        assert a['source_id'] == b['source_id']
        assert a['admission_state'] in schema['source_admission_state_enum']
        aa, bb = dict(a), dict(b)
        if a['source_id'] == 'SOURCE-02':
            aa.pop('role'); bb.pop('role')
        assert aa == bb
    infra, old_infra = dict(m['source_infrastructure']), dict(old_m['source_infrastructure'])
    new_fund, old_fund = infra['sources']['fund'], old_infra['sources']['fund']
    assert infra['sources']['bond'] == old_infra['sources']['bond']
    assert new_fund['adapters'] == ['CSRCIndexAdapter', 'CSRCEIDAdapter']
    assert new_fund['manager_production_dependency'] is False and new_fund['enabled'] is False
    for key in old_fund:
        if key != 'source02_field_admission':
            assert new_fund[key] == old_fund[key]
    for a in (infra, old_infra):
        a.pop('sources'); a.pop('implementation_plan')
    assert infra == old_infra
    assert m['metadata']['runtime_component_trees'] == old_m['metadata']['runtime_component_trees']
    for array_path, id_key in schema['unique_id_fields'].items():
        array = m
        for key in array_path.split('.'):
            array = array[key]
        ids_here = [entry[id_key] for entry in array]
        assert len(ids_here) == len(set(ids_here)), array_path
    for entry in m['code_file_map']:
        source_path = ROOT / entry['path']
        assert source_path.is_file()
        if source_path.suffix == '.py':
            tree = ast.parse(source_path.read_text(encoding='utf-8-sig'))
            symbols = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
            assert {s['name'] for s in entry['public_symbols']} <= symbols, entry['path']
    checks['machine_contract'] = dict(json_yaml_subset_valid=True, schema_unchanged=True,
        actual_code_map_unchanged=True, code_file_paths_and_python_symbols_valid=True,
        only_source02_direct_sales_evidence_policy_contract_changed=True,
        security_budgets_other_sources_unchanged=True, candidate_version='V4')

    # The author verifies this policy shape, not its governance/source approval.
    allowed_codes = ['003718','003722','012860','012861','012871','016452','016453',
                     '017028','017030','018966','018967','018968','018969','019736',
                     '019737','021000','021773','040047','040048','160213','161125']
    policy = new_fund['direct_sales_owner_policy']
    assert policy['policy_id'] == 'OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1'
    assert policy['policy_version'] == 'V1' and policy['policy_effective_date'] == '2026-10-19'
    assert policy['exact_share_codes'] == allowed_codes and len(set(allowed_codes)) == 21
    assert policy['field_group'] == 'DIRECT_SALES_ELIGIBILITY' and policy['value'] == 'YES'
    assert policy['evidence_basis'] == 'OWNER_POLICY_DEFAULT'
    assert policy['official_source_claim'] is False and policy['owner_policy_provenance'] is True
    assert policy['source_id'] is None and policy['official_source_locator'] is None
    assert policy['source'] == 'NOT_APPLICABLE_OWNER_POLICY_DEFAULT'
    assert policy['precedence'] == ['EXPLICIT_CURRENT_OFFICIAL_NEGATIVE', 'EXPLICIT_CURRENT_OFFICIAL_POSITIVE', 'OWNER_POLICY_DEFAULT']
    assert not policy['changes_business_classification']
    source_prefix = 'docs/work-units/SOURCE02-EID-UNIFIED-FORMAL-SOURCE-20261018'
    old_cells = list(csv.DictReader(io.StringIO(prior(source_prefix + '-field-coverage.csv').decode('utf-8-sig'))))
    old_gaps = list(csv.DictReader(io.StringIO(prior(source_prefix + '-gaps.csv').decode('utf-8-sig'))))
    assert len(old_cells) == 711 and len(old_gaps) == 21
    assert {r['share_code'] for r in old_gaps} == set(allowed_codes)
    assert {r['field_group'] for r in old_gaps} == {'DIRECT_SALES_ELIGIBILITY'}
    official = [r for r in old_cells if r['status'] == 'FORMAL_V1']
    assert len(official) == 690
    assert sum(r['field_group'] == 'DIRECT_SALES_ELIGIBILITY' for r in official) == 58
    assert sum(r['field_group'] != 'DIRECT_SALES_ELIGIBILITY' for r in official) == 632
    assert {(r['share_code'],r['field_group']) for r in old_cells if r['status'] != 'FORMAL_V1'} == {(c,'DIRECT_SALES_ELIGIBILITY') for c in allowed_codes}
    checks['owner_policy_shape_and_frozen_source_partition'] = dict(
        policy_id=policy['policy_id'], policy_version='V1', effective_date='2026-10-19', exact_codes=allowed_codes,
        prior_eid_official_cells=690, prior_eid_direct_sales_cells=58, owner_allowed_direct_sales_cells=21,
        source_required_field_groups=8, source_required_field_cells=632, business_field_cells=711,
        official_claim_for_policy=False, official_locator_for_policy=None,
        precedence=policy['precedence'], existing_eid_evidence_preserved=True,
        this_check_is_not_a_source_closure_review=True)

    baseline_links, new_links = [], []
    for item in inventory:
        if item['classification'] == 'INHERITED' or not item['path'].endswith('.md'):
            continue
        path = item['path']
        existing = links_errors(path, prior(path).decode()) if item['classification'] == 'CHANGED' else set()
        errors = links_errors(path, content(path))
        baseline_links.extend([dict(path=path, target=x, reason=r) for x, r in sorted(existing)])
        new_links.extend([dict(path=path, target=x, reason=r) for x, r in sorted(errors - existing)])
    assert not new_links, new_links
    checks['links'] = dict(new_broken_internal_links=0, inherited_link_defects=baseline_links)
    changed = set(git('diff', '--name-only', BASE).decode().splitlines())
    assert not any(p.startswith(('backend/', 'frontend/', 'ops/', '.gpt-codex/')) for p in changed)
    historical = git('ls-tree', '-r', '--name-only', BASE, 'docs/work-units').decode().splitlines()
    # Git performs the tracked-content comparison in one pass, including removals.
    # Parent explicitly owns the new-package byte-preservation attributes.
    # It is metadata outside the frozen inventory, not an old evidence body.
    attributes_path = 'docs/work-units/.gitattributes'
    changed_historical = sorted((set(historical) & changed) - {attributes_path})
    assert not changed_historical
    for scope, (manifest, _, _) in SCOPES.items():
        assert unchanged(manifest)
    diff_check = subprocess.run(['git', 'diff', '--check'], cwd=ROOT, capture_output=True, text=True)
    assert diff_check.returncode == 0, diff_check.stdout + diff_check.stderr
    checks['scope'] = dict(runtime_framework_unchanged=True, historical_workunit_files_checked=len(historical),
        historical_workunit_artifacts_unchanged=True, old_change_records_unchanged=True,
        published_manifests_unchanged=True, diff_check='PASS', network_requests_by_verifier=0)
    checks['new_package_git_attributes'] = dict(path=attributes_path,
        excluded_from_frozen_body_inventory=True, owner='PARENT_EXECUTOR_PACKAGE_METADATA',
        git_blob_sha=blob(attributes_path), sha256=sha((ROOT / attributes_path).read_bytes()),
        changed_from_base=attributes_path in changed)

    canonical_inventory = json.dumps(inventory, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    inventory_hash = sha(canonical_inventory)
    artifact = dict(schema_version=1, status='CANDIDATE_NOT_PUBLISHED_NOT_REVIEWED',
        repository='xqc2098948451-byte/Personal-Asset-Management', repository_id='1403500640',
        authority_instruction_sha256=AUTHORITY_SHA256, source_work_sha=BASE, expected_main_sha=MAIN,
        exact_reviewed_work_sha=None, review_receipts={'Product': 'PENDING', 'Architecture/security/maintainability': 'PENDING',
                                                    'Implementation/DAG': 'PENDING'},
        candidate_inventory_sha256=inventory_hash, frozen_bodies=inventory,
        publication_rule='After exact Work commit and all three fresh PASS/0-material reviews, publish only metadata manifests. Do not alter reviewed bodies or cite self/future SHA.')
    write_json(OUT / (PREFIX + '-candidate-manifest.json'), artifact)
    write_json(OUT / (PREFIX + '-candidate-seal.json'), dict(
        schema_version=1, seal_type='AUTHOR_CANDIDATE_BODY_INVENTORY_NOT_APPROVAL',
        base_sha=BASE, expected_main_sha=MAIN, owner_instruction_sha256=AUTHORITY_SHA256,
        candidate_inventory_sha256=inventory_hash, frozen_body_count=len(inventory),
        reviewed_work_sha=None, governance_reviews='PENDING', publication='NOT_PERFORMED',
        source_closure_review='PENDING', runtime='NOT_IMPLEMENTED_BY_GOVERNANCE_AUTHOR',
        new_package_attributes=checks['new_package_git_attributes'],
        hash_semantics='Git blob SHA and canonical LF content SHA256; independent of CRLF checkout filters.'))
    for scope, (_, version, _) in SCOPES.items():
        rows = [x for x in inventory if x['scope'] == scope]
        lines = [f'# {version} candidate inventory', '', 'Status: CANDIDATE / NOT PUBLISHED / REVIEW PENDING', '',
                 f'Source Work: `{BASE}`; candidate inventory SHA256 `{inventory_hash}`.', '',
                 '正式 manifest 保持原已发布版本；本表只供精确候选审查。exact reviewed Work 与三类 fresh PASS/0-material 回执须在 metadata-only publication 时绑定。', '',
                 '| Path | Candidate Git blob SHA | Classification |', '| --- | --- | --- |']
        lines.extend(f"| {r['path']} | `{r['candidate_blob_sha']}` | {r['classification']} |" for r in rows)
        (OUT / (PREFIX + '-' + scope.lower() + '-candidate.md')).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    result = dict(result='MECHANICAL_CHECKS_PASSED_NOT_INDEPENDENT_REVIEW', phase='PHASE_A_CANDIDATE_MECHANICAL_VALIDATION_ONLY',
                  source_work_sha=BASE, candidate_inventory_sha256=inventory_hash, checks=checks,
                  governance_reviews='PENDING', publication='NOT_PERFORMED', commit='NOT_PERFORMED',
                  source02_admission='NOT_CLAIMED_BY_GOVERNANCE', push='NOT_PERFORMED', merge='NOT_PERFORMED')
    write_json(OUT / (PREFIX + '-verification.json'), result)
    print(json.dumps(dict(result='MECHANICAL_CHECKS_PASSED_NOT_INDEPENDENT_REVIEW', candidate_bodies=len(inventory), prior_frozen_mismatches=0,
          requirements=79, nodes=44, edges=100, candidate_inventory_sha256=inventory_hash,
          review='PENDING', publication='NOT_PERFORMED'), ensure_ascii=False))


if __name__ == '__main__':
    main()
