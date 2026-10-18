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
PREFIX = 'SOURCE02-EID-GOVERNANCE-20261018'
BASE = '5f208c4e0b0378fa6bf72f52b783c8dab241803b'
WORK = '5496857183af852718b53a43e79e2adb8be2d918'
BRANCH = 'source02-eid-unified-source-20261018'
INVENTORY = '3c8164d3933afe1fe6f0f453a3b057f14a8dd59b6d90a7d796d51945a85339e4'
AUTHORITY = '4438395bccb3148061a16a346528b3fe8cf476fecbc590dcdcdc47e70dadfc8a'
RECEIPTS = {
    'Product': ('product', '0e70771add540ee959e2bef5cda0be3a01acea55538f2d2f35023b70f3aaa12d'),
    'Architecture/security/maintainability': ('architecture', '419a9ca988c359e5224a0157aefcc00c72a833ad2a918947a558e66aff5294c8'),
    'Implementation/DAG': ('implementation', '721bf32d2f30d8903b5fa0b62ebee1d0742cd3cee163b074d9beb81b72c7a0a5'),
}
SCOPES = {
    'Product': ('docs/BASELINE_MANIFEST.md', 'PRODUCT_BASELINE_V5', 'BCR-004', 9,
                {'CHANGED': 2, 'NEW': 1, 'INHERITED': 6}),
    'Architecture': ('docs/architecture/ARCHITECTURE_MANIFEST.md', 'ARCHITECTURE_BASELINE_V16', 'ACR-015', 40,
                     {'CHANGED': 4, 'NEW': 1, 'INHERITED': 35}),
    'Implementation': ('docs/implementation/IMPLEMENTATION_MANIFEST.md', 'IMPLEMENTATION_PLAN_V13', 'IPCR-012', 20,
                       {'CHANGED': 3, 'NEW': 1, 'INHERITED': 16}),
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
    # Preserve already checked-out CRLF candidate bytes; compare under original
    # Work's LF content semantics without re-adding/reformatting that old file.
    assert (ROOT / candidate_path).read_bytes().replace(b'\r\n', b'\n') == git('show', WORK + ':' + candidate_path)
    assert candidate['candidate_inventory_sha256'] == INVENTORY
    rows = candidate['frozen_bodies']
    assert sha(json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()) == INVENTORY
    assert len(rows) == 69 and Counter(r['classification'] for r in rows) == {'CHANGED': 9, 'NEW': 3, 'INHERITED': 57}

    receipt_metadata = []
    reviewer_identities = set()
    for scope, (suffix, expected_sha) in RECEIPTS.items():
        path = 'docs/work-units/' + PREFIX + '-' + suffix + '-review.json'
        raw = (ROOT / path).read_bytes()
        receipt = json.loads(raw)
        assert sha(raw) == expected_sha, ('RECEIPT_HASH_MISMATCH', path)
        assert receipt['exact_reviewed_work_sha'] == WORK
        assert receipt['candidate_inventory_sha256'] == INVENTORY
        assert receipt['verdict'] == 'PASS'
        findings = receipt.get('material_findings_count', receipt.get('material_findings'))
        assert findings == 0 or findings == [], ('MATERIAL_FINDINGS', path)
        reviewer = receipt['reviewer']
        identity = reviewer['identity'] if isinstance(reviewer, dict) else reviewer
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
            'Aligned local baselines: `PRODUCT_BASELINE_V5` / `ARCHITECTURE_BASELINE_V16` / `IMPLEMENTATION_PLAN_V13`；Frontend `FRONTEND_BASELINE_V3` 原 blob 继承。', '',
            f'Governance: `MANUAL_GIT_GOVERNANCE`。Authority: Owner 2026-10-18 `SOURCE02 CSRC EID UNIFIED FORMAL SOURCE CONSOLIDATION`；原指令字节 SHA256 `{AUTHORITY}`。Change record: `{record}`。只改变既有 WU014 / SOURCE02 的来源角色。', '',
            f'Exact reviewed Work: `{WORK}`；ordinary parent `{BASE}`。Candidate inventory SHA256 `{INVENTORY}`。69份正文全部精确绑定该 Work；本 metadata-only publication 不修改受审正文。', '',
            '以下三类 fresh 独立治理审查各自 PASS / 0 material findings，均绑定相同 exact Work 与 inventory；不沿用旧 review，不由一类代签其他 scope。', '',
            '| Review scope | Durable receipt | SHA256 | Result |', '| --- | --- | --- | --- |']
        for receipt in receipt_metadata:
            link = relative_link(path, receipt['path'])
            lines.append(f"| {receipt['scope']} | [{Path(receipt['path']).name}]({link}) | `{receipt['sha256']}` | PASS / 0 material findings |")
        lines += ['', f'Prior published manifest / immutable origin chain: `{BASE}:{path}`。旧 manifest 与旧正文、review/FAIL/STOP/evidence/hash/provenance 保留在 Git。INHERITED 逐项与该旧 manifest 精确同 blob。受审正文里的 CANDIDATE / NOT PUBLISHED / PENDING 是原 Work 创作时点，当前本地发布状态以本清单为准；不改原候选 metadata，不引用 publication 自身或未来 SHA。', '',
                  '| Path | Git blob SHA | Classification |', '| --- | --- | --- |']
        for row in scope_rows:
            lines.append(f"| [{row['path']}]({relative_link(path, row['path'])}) | `{row['candidate_blob_sha']}` | {row['classification']} |")
        lines += ['', f"本 scope {count}正文（{classifications['CHANGED']} changed / {classifications['NEW']} new / {classifications['INHERITED']} inherited）；总69正文＝Product9 + Architecture40 + Plan20（9 changed / 3 new / 57 inherited）。79需求/唯一primary、44 WU / 100 DAG边及其他43个WU段落保持。", '',
            '`PRIMARY_FORMAL_FUND_SOURCE=CSRC_EID`，`MANAGER_PRODUCTION_DEPENDENCY=NO`。EID 中基金管理人依法披露且 exact scope / 字段语义 / 时点可验证的字段可作为正式来源；披露主体与平台分开。manager 网站历史证据保留为 historical/corroboration/manual reference，不填 EID-only coverage。方向不是 EID 能力或许可声明。', '',
            '`SOURCE02_STATUS=NOT_PASS`；EID-only 711格 / 79份额完整性、当前用途适用条件与 fresh source accuracy review 尚无本清单授予的结论。缺格须明确，不从旧 manager / parent / 业务已知值补齐。治理 PASS 不等于 SOURCE02 / transport / BodyStore / runtime admission。NAV 仍属 WU013 独立 scope。', '',
            '最终业务freeze保持23 parents / 79 exact shares / 29可购 / 48暂排 / 2不合 / 0未决。WU014 runtime=NO；WU016 started=NO；WU020 started=NO；scheduler/cleanup DISABLED。其他WU、策略、UI、风险、Linux运输/安全/HTTP production授权边界、既有其他来源准入与部署Gate不变。runtime树未改，本治理不运行backend full、不把旧1946称fresh；本轮停于EID source coverage/review结论。']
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
        reviewed_body_count=69, reviewed_body_blob_mismatches=0,
        inherited_body_count=57, changed_body_count=9, new_body_count=3,
        source02_status='NOT_PASS', source_coverage_review_status='NOT_GRANTED_BY_GOVERNANCE_PUBLICATION',
        wu014_runtime_implemented=False, wu016_started=False, wu020_started=False,
        scheduler='DISABLED', cleanup='DISABLED', runtime_component_trees=runtime_trees,
        research_gitattributes_change='EXCLUDED_FROM_GOVERNANCE_PUBLICATION; parent research ownership',
        prior_manifest_immutable_refs=[BASE + ':' + s[0] for s in SCOPES.values()])
    verification = dict(result='PASS', scope='LOCAL_BRANCH_METADATA_ONLY_PUBLICATION',
        exact_reviewed_work_sha=WORK, candidate_inventory_sha256=INVENTORY,
        reviews_verified=3, fresh_pass_zero_material=True, receipt_sha256_verified=True,
        frozen_body_count=69, frozen_body_blob_mismatches=0, inherited_blob_mismatches=0,
        manifest_tables_match_exact_work=True, scope_counts={'Product': 9, 'Architecture': 40, 'Implementation': 20},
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
    print(json.dumps(dict(result='PASS', manifests=3, reviewed_bodies=69, blob_mismatches=0,
         fresh_reviews=3, zero_material=True, local_branch_only=True, source02='NOT_PASS',
         commit='NOT_PERFORMED', push='NOT_PERFORMED', merge='NOT_PERFORMED'), ensure_ascii=False))


if __name__ == '__main__':
    main()
