"""Publish/verify local-branch governance metadata from immutable reviewed Work.

No Git mutation, commit, push, merge, application import or network operation.
The only published bodies written are the three official manifest files.
Use --verify-only after the parent creates its metadata-only publication commit.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/work-units'
PREFIX = 'SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019'
BASE = '2604d623a891ff062008b7572c6c2a6f05c8cca3'
WORK = '2b22eec80320b414f384247495aac41a2ec1e00c'
BRANCH = 'wu014-close-source02-owner-default-direct-sales-20261019'
INVENTORY = '61f98b1b75c3ef54c8b716cec7a967fe47aa2f4abae54f5a4a9a5af564d61007'
AUTHORITY = '4f2163dc868485cef87e081a334e1cec2cdecd9ece5c0edfa80a9daaf2e19d22'
RECEIPTS = {
    'Product': ('product', 'eb43e1ab72e1b50ff2350b486ea1194ddc1748fba8e1a952001af19664d0cd9b'),
    'Architecture/security/maintainability': ('architecture', '50e7c64ad2392bb2ad9d6ff658ab8164f4b57add7530ddabc353ed1edc37c02e'),
    'Implementation/DAG': ('implementation', 'a93347e6686ef254addbcacd676369ac450db0dba78fadf0f368ea432c8d6822'),
}
SCOPES = {
    'Product': ('docs/BASELINE_MANIFEST.md', 'PRODUCT_BASELINE_V6', 'BCR-005', 10,
                {'CHANGED': 2, 'NEW': 1, 'INHERITED': 7}),
    'Architecture': ('docs/architecture/ARCHITECTURE_MANIFEST.md', 'ARCHITECTURE_BASELINE_V17', 'ACR-016', 41,
                     {'CHANGED': 4, 'NEW': 1, 'INHERITED': 36}),
    'Implementation': ('docs/implementation/IMPLEMENTATION_MANIFEST.md', 'IMPLEMENTATION_PLAN_V14', 'IPCR-013', 21,
                       {'CHANGED': 3, 'NEW': 1, 'INHERITED': 17}),
}


def git(*args: str, data: bytes | None = None) -> bytes:
    return subprocess.check_output(['git', '-c', 'core.safecrlf=false', *args], cwd=ROOT,
                                   input=data, stderr=subprocess.PIPE)


def git_blob(revision: str, path: str) -> str:
    return git('rev-parse', revision + ':' + path).decode().strip()


def current_blob(path: str) -> str:
    return git('hash-object', '--path=' + path, path).decode().strip()


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def json_write(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def relative_link(manifest: str, target: str) -> str:
    return Path(os.path.relpath(ROOT / target, (ROOT / manifest).parent)).as_posix()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    assert git('branch', '--show-current').decode().strip() == BRANCH
    assert git('rev-parse', WORK + '^').decode().strip() == BASE
    git('merge-base', '--is-ancestor', WORK, 'HEAD')
    candidate_path = 'docs/work-units/' + PREFIX + '-candidate-manifest.json'
    candidate = json.loads(git('show', WORK + ':' + candidate_path))
    # The reviewed package has -text attributes: preserve its exact stored bytes.
    assert (ROOT / candidate_path).read_bytes() == git('show', WORK + ':' + candidate_path)
    assert candidate['candidate_inventory_sha256'] == INVENTORY
    rows = candidate['frozen_bodies']
    assert sha(json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()) == INVENTORY
    assert len(rows) == 72 and Counter(r['classification'] for r in rows) == {'CHANGED': 9, 'NEW': 3, 'INHERITED': 60}

    receipt_metadata = []
    reviewer_identities = set()
    for scope, (suffix, expected_sha) in RECEIPTS.items():
        path = 'docs/work-units/' + PREFIX + '-' + suffix + '-review.json'
        raw = (ROOT / path).read_bytes()
        receipt = json.loads(raw)
        assert len(expected_sha) == 64, ('RECEIPT_HASH_NOT_PINNED_WAIT_FOR_PARENT', scope)
        assert sha(raw) == expected_sha, ('RECEIPT_HASH_MISMATCH', path)
        bound = [receipt[k] for k in ('exact_reviewed_work_sha','reviewed_work_sha','work_sha') if k in receipt]
        assert bound and all(v == WORK for v in bound), ('REVIEW_WORK_BINDING', path)
        assert receipt['candidate_inventory_sha256'] == INVENTORY
        assert receipt.get('verdict', receipt.get('result')) == 'PASS'
        findings = receipt.get('material_findings_count', receipt.get('material_findings'))
        assert findings == 0 or findings == [], ('MATERIAL_FINDINGS', path)
        if 'material_findings' in receipt:
            assert receipt['material_findings'] == [] or receipt['material_findings'] == 0
        reviewer = receipt.get('reviewer', receipt.get('independence'))
        identity = reviewer.get('identity', reviewer.get('reviewer_identity')) if isinstance(reviewer, dict) else reviewer
        assert isinstance(identity, str) and identity
        reviewer_identities.add(identity)
        receipt_metadata.append(dict(scope=scope, path=path, sha256=expected_sha,
                                     reviewer=identity, verdict='PASS', material_findings=0,
                                     exact_reviewed_work_sha=WORK, candidate_inventory_sha256=INVENTORY))
    assert len(reviewer_identities) == 3

    prior_manifest_rows = {}
    frozen_mismatches = []
    for scope, (path, version, _, count, classifications) in SCOPES.items():
        scope_rows = [r for r in rows if r['scope'] == scope]
        assert len(scope_rows) == count and Counter(r['classification'] for r in scope_rows) == classifications
        old = git('show', BASE + ':' + path).decode()
        previous = dict(re.findall(r'^\| \[(docs/[^\]]+)\]\([^\n]+?\) \| `([0-9a-f]{40})` \| [A-Z]+ \|$', old, re.M))
        prior_manifest_rows[scope] = previous
        assert len(previous) == count - 1
        for row in scope_rows:
            target = row['path']
            expected = row['candidate_blob_sha']
            if git_blob(WORK, target) != expected or current_blob(target) != expected:
                frozen_mismatches.append(target)
            assert sha(git('show', WORK + ':' + target)) == row['canonical_content_sha256']
            assert sha((ROOT / target).read_bytes().replace(b'\r\n', b'\n')) == row['canonical_content_sha256']
            assert row['baseline'] == version
            if row['classification'] == 'INHERITED':
                assert expected == previous[target] == row['prior_blob_sha']
            elif row['classification'] == 'CHANGED':
                assert previous[target] == row['prior_blob_sha'] and expected != previous[target]
            else:
                assert row['classification'] == 'NEW' and target not in previous
    assert not frozen_mismatches, frozen_mismatches

    # Preserve reviewed candidate author-time metadata, history and runtime.
    preexisting_work_paths = git('ls-tree', '-r', '--name-only', WORK, 'docs/work-units').decode().splitlines()
    changed = set(git('diff', '--name-only', WORK).decode().splitlines())
    work_tracked = set(git('ls-tree', '-r', '--name-only', WORK).decode().splitlines())
    allowed_changed = {s[0] for s in SCOPES.values()} | {'docs/work-units/.gitattributes'}
    assert (changed & work_tracked) <= allowed_changed, ('UNEXPECTED_TRACKED_CHANGE', (changed & work_tracked) - allowed_changed)
    for path in preexisting_work_paths:
        if path != 'docs/work-units/.gitattributes':
            assert path not in changed, ('HISTORICAL_OR_CANDIDATE_BODY_CHANGED', path)
    business_path = 'docs/work-units/FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv'
    frozen_business = git('show', '50a77fb7d42ba7a32cf25a04785de28b6cdc26d8:' + business_path)
    assert git('show', WORK + ':' + business_path) == frozen_business
    assert current_blob(business_path) == git_blob(WORK, business_path)
    business = list(csv.DictReader(io.StringIO(frozen_business.decode('utf-8-sig'))))
    assert len(business) == 79 and len({r['parent_code'] for r in business}) == 23
    assert Counter(r['eligibility'] for r in business) == {'CURRENTLY_AVAILABLE': 29, 'TEMPORARY_CURRENT_EXCLUSION': 48, 'INELIGIBLE': 2}
    runtime_trees = {name: git('rev-parse', WORK + ':' + name).decode().strip()
                     for name in ('backend', 'frontend', 'ops', '.gpt-codex')}
    for name in runtime_trees:
        assert not git('diff', '--name-only', WORK, '--', name)

    manifest_texts = {}
    for scope, (path, version, record, count, classifications) in SCOPES.items():
        scope_rows = [r for r in rows if r['scope'] == scope]
        lines = [f'# {version} 冻结清单', '',
            'Repository: `xqc2098948451-byte/Personal-Asset-Management` / ID `1403500640`', '',
            f'Baseline: `{version}` / `FROZEN / PUBLISHED` / `LOCAL_BRANCH_ONLY`', '',
            f'Publication branch: `{BRANCH}`。本清单仅在本地该分支发布；`MAIN_INTEGRATION=NOT_PERFORMED`、`PUSH=NOT_PERFORMED`、`MERGE=NOT_PERFORMED`。不声明 main 已采用本版本。', '',
            'Aligned local baselines: `PRODUCT_BASELINE_V6` / `ARCHITECTURE_BASELINE_V17` / `IMPLEMENTATION_PLAN_V14`；Frontend `FRONTEND_BASELINE_V3` 原 blob 继承。', '',
            f'Governance: `MANUAL_GIT_GOVERNANCE`。Authority: Owner 2026-10-19 `CLOSE WU-014 SOURCE02 WITH OWNER DEFAULT DIRECT-SALES POLICY + COMPLETE FORMAL WU-014 RUNTIME CANDIDATE`；原指令字节 SHA256 `{AUTHORITY}`。Change record: `{record}`。仅改变既有WU014/SOURCE02的direct-sales证据要求及关联gate/本轮执行停止点，不改业务分类。', '',
            f'Exact reviewed Work: `{WORK}`；ordinary parent `{BASE}`。Candidate inventory SHA256 `{INVENTORY}`。72份正文全部精确绑定该 Work；本 metadata-only publication 不修改受审正文。', '',
            '以下三类 fresh 独立治理审查各自 PASS / 0 material findings，均绑定相同 exact Work 与 inventory；不沿用旧 review，不由一类代签其他 scope。', '',
            '| Review scope | Durable receipt | SHA256 | Result |', '| --- | --- | --- | --- |']
        for receipt in receipt_metadata:
            link = relative_link(path, receipt['path'])
            lines.append(f"| {receipt['scope']} | [{Path(receipt['path']).name}]({link}) | `{receipt['sha256']}` | PASS / 0 material findings |")
        lines += ['', f'Prior published manifest / immutable origin chain: `{BASE}:{path}`。旧 manifest 与旧正文、review/FAIL/STOP/evidence/hash/provenance 保留在 Git。INHERITED 逐项与该旧 manifest 精确同 blob。受审正文里的 CANDIDATE / NOT PUBLISHED / PENDING 是原 Work 创作时点，当前本地发布状态以本清单为准；不改原候选 metadata，不引用 publication 自身或未来 SHA。', '',
                  '| Path | Git blob SHA | Classification |', '| --- | --- | --- |']
        for row in scope_rows:
            lines.append(f"| [{row['path']}]({relative_link(path, row['path'])}) | `{row['candidate_blob_sha']}` | {row['classification']} |")
        lines += ['', f"本 scope {count}正文（{classifications['CHANGED']} changed / {classifications['NEW']} new / {classifications['INHERITED']} inherited）；总72正文＝Product10 + Architecture41 + Plan21（9 changed / 3 new / 60 inherited）。79需求/唯一primary、44 WU / 100 DAG边及其他43个WU段落保持。", '',
            '`PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID` / `MANAGER_PRODUCTION_DEPENDENCY=NO`保持。仅BCR005明确21个exact code的DIRECT_SALES_ELIGIBILITY允许OWNER_POLICY_DEFAULT（policy_id OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1 / version V1 / effective2026-10-19），不扩至其他字段/份额。当前explicit official negative > positive > Owner default；Owner保留policy provenance、official_source_claim=false、source_id=null/NOT_APPLICABLE，不造official URL/document locator。58个EID direct-sales保留官方证据；其他八组632格仍official required；九business格711=690EID+21Owner，绝不称official/EID711。availability原basis/五分类不改，manager历史仍仅historical/corroboration/manual reference。', '',
            '`SOURCE02_STATUS=NOT_PASS`，直至独立closure审查验证79/79 exact mapping、632/632 official-required、direct-sales79/79（58EID+21Owner）、business711/711（690EID+21Owner）、business守恒及当前用途条件，并fresh review PASS/0 material。治理publication不自授SOURCE02/source/transport/BodyStore/runtime PASS。NAV/WU013/SOURCE01独立不改。不得从manager/parent/已知值或额外Owner默认填其他缺格，不继续找manager/第三方。', '',
            '最终业务freeze保持23parents /79shares /29可购48暂排2不合0未决，INELIGIBLE不因default YES重分类。本治理发布时WU014 runtime=NO；新指令明确closure fresh review PASS后本轮直接继续WU014候选，targeted→fresh独立code/security/maintainability review→最终exact tree fresh full后STOP返回Owner作集成决定，不开始WU016/WU020/下一WU，scheduler/cleanup仍DISABLED，不push/merge。Machine V4冻结基图+固定路径WU014 exact-runtime actual overlay协议按ACR016；overlay须code/tree/hash匹配并同受fresh review/full，缺失/失配MACHINE_MAP_STALE。其他WU/策略/UI/风险、安全/HTTP production/BodyStore/部署Gate不变；本docs-only治理不运行backend full、不把历史1946称fresh。']
        manifest_texts[path] = '\n'.join(lines) + '\n'

    if args.verify_only:
        for path, expected_text in manifest_texts.items():
            assert (ROOT / path).read_text(encoding='utf-8-sig') == expected_text, ('PUBLICATION_MANIFEST_MISMATCH', path)
    else:
        # All review/binding/body checks above finish before any publication write.
        for path, expected_text in manifest_texts.items():
            assert current_blob(path) == git_blob(WORK, path) or (ROOT / path).read_text(encoding='utf-8-sig') == expected_text
        for path, expected_text in manifest_texts.items():
            (ROOT / path).write_text(expected_text, encoding='utf-8', newline='\n')

    actual_manifest_metadata = []
    for scope, (path, version, _, count, classifications) in SCOPES.items():
        text = (ROOT / path).read_text(encoding='utf-8-sig')
        observed = re.findall(r'^\| \[(docs/[^\]]+)\]\([^\n]+?\) \| `([0-9a-f]{40})` \| ([A-Z]+) \|$', text, re.M)
        wanted = [(r['path'], r['candidate_blob_sha'], r['classification']) for r in rows if r['scope'] == scope]
        assert observed == wanted and len(observed) == count
        actual_manifest_metadata.append(dict(scope=scope, path=path, baseline=version,
            status='FROZEN / PUBLISHED / LOCAL_BRANCH_ONLY', count=count, classifications=classifications,
            sha256=sha(text.encode('utf-8')), sha256_scope='CANONICAL_GIT_TEXT_LF',
            git_blob_sha=current_blob(path)))
    for row in rows:
        assert current_blob(row['path']) == git_blob(WORK, row['path']) == row['candidate_blob_sha']
    diff_check = subprocess.run(['git', 'diff', '--check'], cwd=ROOT, capture_output=True, text=True)
    assert diff_check.returncode == 0, diff_check.stdout + diff_check.stderr
    publication = dict(schema_version=1, type='LOCAL_BRANCH_METADATA_ONLY_GOVERNANCE_PUBLICATION',
        branch=BRANCH, source_work_sha=BASE, exact_reviewed_work_sha=WORK,
        candidate_inventory_sha256=INVENTORY, owner_instruction_sha256=AUTHORITY,
        publication_status='FROZEN / PUBLISHED / LOCAL_BRANCH_ONLY',
        publication_commit='NOT_ASSIGNED_IN_ARTIFACT; see ordinary Git history',
        main_integration='NOT_PERFORMED', push='NOT_PERFORMED', merge='NOT_PERFORMED',
        reviews=receipt_metadata, manifests=actual_manifest_metadata,
        reviewed_body_count=72, reviewed_body_blob_mismatches=0,
        inherited_body_count=60, changed_body_count=9, new_body_count=3,
        source02_status='NOT_PASS', source_coverage_review_status='NOT_GRANTED_BY_GOVERNANCE_PUBLICATION',
        coverage_contract=dict(business_cells=711, official_eid_cells=690,
            owner_allowed_default_cells=21, source_required_field_groups=8,
            source_required_field_cells=632, direct_sales_eid_cells=58,
            policy_id='OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1', effective_date='2026-10-19',
            owner_default_is_official=False, this_is_not_a_closure_verdict=True),
        wu014_runtime_implemented=False, wu016_started=False, wu020_started=False,
        scheduler='DISABLED', cleanup='DISABLED', runtime_component_trees=runtime_trees,
        research_gitattributes_change='EXCLUDED_FROM_GOVERNANCE_PUBLICATION; parent research ownership',
        prior_manifest_immutable_refs=[BASE + ':' + s[0] for s in SCOPES.values()])
    verification = dict(result='PASS', scope='LOCAL_BRANCH_METADATA_ONLY_PUBLICATION',
        exact_reviewed_work_sha=WORK, candidate_inventory_sha256=INVENTORY,
        reviews_verified=3, fresh_pass_zero_material=True, receipt_sha256_verified=True,
        frozen_body_count=72, frozen_body_blob_mismatches=0, inherited_blob_mismatches=0,
        manifest_tables_match_exact_work=True, scope_counts={'Product': 10, 'Architecture': 41, 'Implementation': 21},
        published_manifests=actual_manifest_metadata, requirements=79, wu_nodes=44, dag_edges=100,
        dag_and_requirement_mapping_blobs_unchanged=True, business_freeze_unchanged=True,
        business_counts={'parents': 23, 'exact_shares': 79, 'currently_available': 29, 'temporary_exclusion': 48, 'ineligible': 2, 'unresolved': 0},
        candidate_author_time_pending_metadata_preserved=True, historical_artifacts_unchanged=True,
        runtime_framework_unchanged=True, diff_check='PASS', network_requests=0,
        source02_status='NOT_PASS', runtime_implemented=False, scheduler_cleanup_enabled=False,
        main_integration='NOT_PERFORMED', commit_by_this_script='NOT_PERFORMED', push='NOT_PERFORMED', merge='NOT_PERFORMED')
    if not args.verify_only:
        json_write(OUT / (PREFIX + '-publication.json'), publication)
    else:
        recorded = json.loads((OUT / (PREFIX + '-publication.json')).read_bytes())
        assert recorded == publication, 'PUBLICATION_RECORD_MISMATCH'
    json_write(OUT / (PREFIX + '-publication-verification.json'), verification)
    print(json.dumps(dict(result='PASS', manifests=3, reviewed_bodies=72, blob_mismatches=0,
         fresh_reviews=3, zero_material=True, local_branch_only=True, source02='NOT_PASS',
         commit='NOT_PERFORMED', push='NOT_PERFORMED', merge='NOT_PERFORMED'), ensure_ascii=False))


if __name__ == '__main__':
    main()
