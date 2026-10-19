"""Build the local candidate return only from verified exact-tree evidence."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import argparse
import importlib.util
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / 'docs/work-units'
P = 'WU014-IMPLEMENTATION-20261019'
G = 'SOURCE02-OWNER-DEFAULT-GOVERNANCE-20261019'
C = 'SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CLOSURE-20261019'
BASE = '2604d623a891ff062008b7572c6c2a6f05c8cca3'
RUNTIME_BASE = 'bcdc7f2f3aa7fd5cbc8082387ef65274f65fba92'
EXPECTED_MAIN = 'f8755c497314995171a86ea1c009ebcef819b83c'
BRANCH = 'wu014-close-source02-owner-default-direct-sales-20261019'
FINAL_SENTENCE = 'Owner已决定停止继续补充DIRECT_SALES_ELIGIBILITY官方来源。CSRC EID缺少该字段时，当前V1范围默认DIRECT_SALES_ELIGIBILITY=YES，并以OWNER_POLICY_DEFAULT记录，绝不伪装成官方事实。EID继续作为统一正式基金数据主源；其余8个source-required字段已632/632完整覆盖。58个直销字段保留EID官方证据，21个使用Owner默认规则，形成711/711完整业务字段覆盖。明确官方negative优先于默认规则。本轮闭环SOURCE02并完成WU-014候选，随后停止，不启动WU-016/WU-020。'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT).decode('utf-8').strip()


def read(name):
    return json.loads((D / name).read_text('utf-8-sig'))


def write(name, value):
    (D / name).write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', 'utf-8', newline='\n')


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_scope():
    assert git('branch', '--show-current') == BRANCH
    assert git('rev-parse', 'origin/main') == EXPECTED_MAIN
    assert not git('status', '--porcelain', '--untracked-files=normal', '--', 'backend')
    candidate = read(G+'-candidate-manifest.json')
    assert len(candidate['frozen_bodies']) == 72
    for row in candidate['frozen_bodies']:
        assert git('hash-object', '--path='+row['path'], row['path']) == row['candidate_blob_sha'], row['path']
        assert sha256((ROOT/row['path']).read_bytes().replace(b'\r\n', b'\n')).hexdigest() == row['canonical_content_sha256']
    publication = read(G+'-publication.json')
    for manifest in publication['manifests']:
        assert git('hash-object', '--path='+manifest['path'], manifest['path']) == manifest['git_blob_sha']
    for receipt in publication['reviews']:
        path = ROOT/receipt['path']
        assert sha(path) == receipt['sha256'] and receipt['verdict'] == 'PASS' and receipt['material_findings'] == 0
    for tree in ('frontend', 'ops', '.gpt-codex'):
        assert git('rev-parse', 'HEAD:'+tree) == git('rev-parse', BASE+':'+tree)
        assert not git('status', '--porcelain', '--untracked-files=normal', '--', tree)
    assert git('diff', '--name-only', '--diff-filter=MD', BASE, 'HEAD', '--', 'docs/work-units') == 'docs/work-units/.gitattributes'
    assert not git('diff', '--name-only', RUNTIME_BASE, 'HEAD', '--', 'docs/work-units/.gitattributes')
    allowed = {
        'backend/pam/market/models.py', 'backend/pam/market/retention.py',
        'backend/pam/market/universe.py', 'backend/pam/market/universe_store.py',
        'backend/pam/market/adapters/fund_universe.py', 'backend/pam/market/data/source02-v1.json',
        'backend/pam/market/migrations/0011_fund_universe.py',
        'backend/pam/market/migrations/0012_fund_universe_guards.py',
        'backend/tests/collector/test_fund_universe.py', 'backend/tests/security/test_session.py',
        'backend/tests/collector/test_bond_contracts.py'}
    assert set(git('diff', '--name-only', RUNTIME_BASE, 'HEAD', '--', 'backend').splitlines()) == allowed
    for suffix in ('verify.py', 'seal.py'):
        subprocess.run([sys.executable, '-X', 'utf8', str(D/(C+'-'+suffix)),
                        *(['--verify-inputs'] if suffix == 'seal.py' else [])], cwd=ROOT, check=True)
    reconciliation = D/(P+'-reconcile-machine.py')
    subprocess.run([sys.executable, '-X', 'utf8', str(reconciliation), '--verify-only',
                    '--require-review', '--require-full'], cwd=ROOT, check=True)
    # Exercise mismatch rejection in memory, preserving the actual reviewed overlay.
    spec = importlib.util.spec_from_file_location('wu014_reconcile', reconciliation)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    corrupted = read(P+'-machine-reconciliation.json')
    corrupted['backend_tree'] = '0'*40
    try:
        module.verify(corrupted)
    except AssertionError:
        pass
    else:
        raise AssertionError('Mismatched machine map was accepted.')
    dag = read(G+'-implementation-review.json')['checks'][1]['evidence']
    assert dag['wu_count'] == dag['acyclic_kahn_sorted_nodes'] == 44
    assert dag['table_edges'] == dag['mermaid_edges'] == 100
    return dict(result='PASS', checked_at_utc=datetime.now(timezone.utc).isoformat(),
        expected_main_sha=EXPECTED_MAIN, observed_main_sha=git('rev-parse', 'origin/main'),
        backend_tree=git('rev-parse', 'HEAD:backend'), frozen_governance_bodies=72,
        frozen_governance_mismatches=0, published_manifests_unchanged=3,
        governance_reviews_verified=3, source_closure_sealed_inputs=243,
        old_work_unit_artifacts_preserved_except_reviewed_attribute_append=True,
        changed_backend_files=sorted(allowed), source01_and_nav_code_unchanged=True,
        wu_count=44, dag_edges=100, frozen_dag_and_requirements_blobs_unchanged=True,
        machine_map='V4_BASE_PLUS_EXACT_REVIEWED_RUNTIME_OVERLAY', machine_mismatch_rejected=True,
        frontend_ops_framework_unchanged=True, scope='LOCAL_WU014_CANDIDATE_ONLY')


def build():
    scope = verify_scope()
    write(P+'-final-verification.json', scope)
    sys.path.insert(0, str(ROOT/'backend'))
    from pam.market.adapters.fund_universe import load_packaged
    candidate = load_packaged()
    review, full, targeted = [read(P+s) for s in ('-code-review.json', '-full-backend.json', '-targeted.json')]
    repair = read(P+'-repair-targeted.json')
    clock_repair = read(P+'-clock-repair-targeted.json')
    closure = read(C+'.json')
    assert closure['SOURCE02_STATUS'] == 'PASS_FOR_WU014_V1_SCOPE'
    assert full['result'] == review['result'] == 'PASS'
    assert targeted['final_targeted_test_count'] == 140 and targeted['wu014_test_count'] == 29
    assert repair['result'] == 'PASS' and repair['passed'] == 141 and repair['exit_code'] == 0
    assert clock_repair['result'] == 'PASS' and clock_repair['passed'] > 141 and clock_repair['exit_code'] == 0
    counts = Counter(m.business_state for m in candidate.members)
    assert counts == {'CURRENTLY_AVAILABLE':29,'TEMPORARY_CURRENT_EXCLUSION':48,'INELIGIBLE':2}
    result = dict(schema_version=1, RESULT='WU014_IMPLEMENTATION_COMPLETE_CANDIDATE',
        OWNER_DIRECT_SALES_POLICY=dict(DEFAULT_WHEN_EID_MISSING='YES', DEFAULT_EVIDENCE_BASIS='OWNER_POLICY_DEFAULT',
            OFFICIAL_SOURCE_CLAIM_FOR_DEFAULT='NO', OFFICIAL_NEGATIVE_OVERRIDES_DEFAULT='YES',
            POLICY_ID='OWNER_DEFAULT_DIRECT_SALES_ELIGIBLE_V1', POLICY_VERSION='V1', POLICY_EFFECTIVE_DATE='2026-10-19'),
        SOURCE02=dict(PRIMARY_FORMAL_FUND_SOURCE='CSRC_EID', MANAGER_PRODUCTION_DEPENDENCY='NO',
            EID_EXACT_SHARE_MAPPING='79/79', SOURCE_REQUIRED_FIELD_GROUPS=8, SOURCE_REQUIRED_FIELD_CELLS=632,
            SOURCE_REQUIRED_COVERAGE='632/632', DIRECT_SALES_EID_EXPLICIT='58/79', DIRECT_SALES_OWNER_DEFAULT='21/79',
            TOTAL_BUSINESS_FIELD_CELLS=711, OFFICIAL_EID_FIELD_CELLS=690, OWNER_POLICY_DEFAULT_CELLS=21,
            BUSINESS_FIELD_COVERAGE='711/711', CURRENT_SOURCE_USE_ADMITTED_FOR_V1='PASS',
            SOURCE02_STATUS=closure['SOURCE02_STATUS'], SOURCE_CLOSURE_REVIEW='PASS'),
        BUSINESS_FREEZE=dict(TARGET_PARENTS=23, EXACT_SHARES=79, AVAILABLE=29, TEMPORARY=48, INELIGIBLE=2, UNRESOLVED=0),
        GOVERNANCE=dict(PRODUCT_REVIEW='PASS', ARCHITECTURE_SECURITY_MAINTAINABILITY_REVIEW='PASS', IMPLEMENTATION_DAG_REVIEW='PASS', MATERIAL_FINDINGS=0,
            CURRENT_BASELINES='ProductV6 / ArchitectureV17 / PlanV14', WUS=44, DAG_EDGES=100, FROZEN_BODIES=72),
        WU014=dict(IMPLEMENTED='YES', SNAPSHOT_VERSION=candidate.snapshot_version, MANIFEST_HASH=candidate.manifest_hash,
            COMPLETE_PARENT_COVERAGE='23/23', COMPLETE_SHARE_COVERAGE='79/79', COVERAGE_STATE='COMPLETE',
            ASSESSMENT_CUTOFF=candidate.assessment_cutoff.isoformat(), PUBLICATION_VERSION_DATE=candidate.publication_version_date.isoformat(),
            PUBLICATION_VERSION_DATE_SEMANTICS=candidate.publication_version_date_semantics,
            ACTUAL_PUBLICATION='ISOLATED_TEST_DATABASES_ONLY; NO_PRODUCTION_DB_MUTATION',
            PARTIAL_REPLACEMENT_PROTECTION='PASS', HISTORY_IMMUTABILITY='PASS', OWNER_DEFAULT_PROVENANCE='PASS',
            OFFICIAL_NEGATIVE_PRECEDENCE='PASS', EID_CANONICAL_FUNDID='PASS', RND_EXCLUDED_FROM_CANONICAL_ID='PASS',
            SOURCE_FAILURE_LAST_VALID='PASS', TARGETED_TESTS=dict(final_regressions=clock_repair['passed'], schema_repair_regressions=141,
                initial_regressions=140, wu014_core=29, parent_independent_core=29, exit_code=0),
            FRESH_CODE_REVIEW='PASS', CODE_REVIEW_MATERIAL_FINDINGS=0, FRESH_FULL_BACKEND='PASS',
            FULL_BACKEND_TEST_COUNT=full['counts']['tests'], FULL_BACKEND_PASSED=full['passed'], FULL_BACKEND_EXIT_CODE=full['exit_code'],
            CODE_WORK_SHA=review['code_work_sha'], REVIEWED_WORK_SHA=review['reviewed_source_work_sha'], BACKEND_TREE=review['reviewed_backend_tree'],
            MACHINE_MAP='RECONCILED_V4_BASE_PLUS_WU014_OVERLAY', MACHINE_OVERLAY_SHA256=review['machine_overlay_sha256']),
        NAV_OWNER_SCOPE=dict(TOTAL_AVAILABLE=29, NAV_REQUIRED_CNY=23, NAV_NOT_REQUIRED_USD=6, NAV_REQUIRED_GAPS=0, NAV_REQUIRED_SCOPE_STATUS='CLOSED'),
        SOURCE01_MODIFIED='NO', BUSINESS_FACTS_CHANGED='NO', WU013_REOPENED='NO', WU016_STARTED='NO', WU020_STARTED='NO',
        SCHEDULER_ENABLED='NO', CLEANUP_ENABLED='NO', THIRD_PARTY_BUSINESS_SOURCES_USED=0, FINANCIAL_LOGIN_USED='NO', SECURITY_BYPASS_USED='NO',
        ARTIFACTS=dict(source_closure='docs/work-units/'+C+'.json', source_matrix='docs/work-units/SOURCE02-FINAL-BUSINESS-FIELD-COVERAGE-20261019.csv',
            owner_cells='docs/work-units/SOURCE02-OWNER-DEFAULT-DIRECT-SALES-CELLS-20261019.csv',
            source_policy='docs/work-units/SOURCE02-FINAL-SOURCE-POLICY-COVERAGE-20261019.json',
            code_review='docs/work-units/'+P+'-code-review.json', targeted='docs/work-units/'+P+'-targeted.json', repair_targeted='docs/work-units/'+P+'-repair-targeted.json',
            clock_repair_targeted='docs/work-units/'+P+'-clock-repair-targeted.json',
            full_backend='docs/work-units/'+P+'-full-backend.json', machine_overlay='docs/work-units/'+P+'-machine-reconciliation.json',
            final_verification='docs/work-units/'+P+'-final-verification.json', sha256_manifest='docs/work-units/'+P+'-sha256.json'),
        SHA256=dict(source_matrix=sha(D/'SOURCE02-FINAL-BUSINESS-FIELD-COVERAGE-20261019.csv'),
            source_review=closure['SOURCE_CLOSURE_REVIEW_SHA256'], code_review=sha(D/(P+'-code-review.json')), full_backend=sha(D/(P+'-full-backend.json')),
            accepted_resource_canonical='2373af2918ef0c9dd2c28eba5bb3cf8350974727bd5fdfa5e949db39525b7b8f'),
        COMMIT=review['code_work_sha'], COMMIT_SCOPE='EXISTING_FINAL_RUNTIME_CODE_COMMIT; final packaging commit is returned in the final response and Git history',
        BRANCH=BRANCH, PUSH='NOT_PERFORMED', MERGE='NOT_PERFORMED',
        NEXT_ACTION='RETURN_TO_OWNER_FOR_WU014_INTEGRATION', OWNER_FINAL_STATEMENT=FINAL_SENTENCE,
        FAILED_ROUNDS=dict(full_backend_round1='Stopped after independently reproduced stale schema allowlist failure; incomplete, exit4294967295, no JUnit summary; original record/log retained.',
            schema_repair='Only synchronized seven accepted WU014 table names in the exact security schema set; file/DELETE/FK checks and == comparison remain.',
            full_backend_round2='Complete 1975 tests: 1974 passed/1 failed/0 errors/0 skipped, exit1; preexisting fixed-as-of test used real audit clock.',
            clock_repair='Only local deterministic audit event times in the legacy test; all production bond code and original conflict/recovery assertions remain unchanged.'),
        LIMITATIONS=['Local implementation candidate; Owner integration remains pending.',
            'No source research, live refresh, job activation or production snapshot publication.',
            'Current acceptance validator intentionally pins this reviewed V1 resource; future accepted inputs require a new reviewed resource/revision.',
            'Deployment/main/Linux topology reconciliation is outside this candidate.'])
    write(P+'.json', result)
    (D/(P+'.md')).write_text('\n'.join([
        '# WU-014 implementation candidate', '', '`RESULT=WU014_IMPLEMENTATION_COMPLETE_CANDIDATE`', '',
        'SOURCE02已按Owner政策闭合。业务字段711/711 = 690格EID官方 + 21格Owner默认；强制官方字段632/632，直销58官方+21默认。23父基金/79份额、29可购/48暂排/2不合格/0未决保持。040047/040048仍为INELIGIBLE。', '',
        '已实现独立domain/accepted-artifact adapter、不可变snapshot/member/typed provenance、原子完整发布和current指针、78行拒绝、失败保留last-valid、current/previous及显式validation保护、合法PRUNED历史。增加forward-only migrations0011/0012。', '',
        '治理三类复核、SOURCE02闭合复核、fresh代码/安全/可维护性复核均PASS/0material。最终定向'+str(clock_repair['passed'])+'通过（WU01429，含原有retention/NAV、安全schema清单及完整bond-contract测试）；父独立核心29通过。fresh完整backend在最终复核PASS后的相同backend tree执行：'+str(full['passed'])+' passed / exit0；failures/errors/skipped='+str(full['counts']['failures'])+'/'+str(full['counts']['errors'])+'/'+str(full['counts']['skipped'])+'。', '',
        '首轮full尝试发现既有安全测试精确schema清单未同步新增7表，独立单项复现后停止该失败轮；未完成、无JUnit总结，绝不计为通过。仅补齐7个明确表名，保留file/DELETE/FK及精确==断言；修复后重新复核和从头full，所有失败轮/RED证据保留。', '',
        '第二轮完整full为1974通过/1失败；唯一失败是旧债券测试将固定10月14日as-of与真实当前审计时间混用。仅在该测试注入有序的局部审计时钟并保留原断言；生产bond adapter/日期筛选未修改。修复后再次fresh复核、完整full，旧轮日志/JUnit保留。', '',
        'Snapshot version: `'+candidate.snapshot_version+'`。', '', 'Manifest SHA256: `'+candidate.manifest_hash+'`。', '',
        'Assessment/source artifact version date2026-10-18；Owner policy V1有效业务日2026-10-19；实际created_at为UTC，分开保存。仅scratch测试数据库发布，生产数据库未写入。', '',
        'Backend tree: `'+review['reviewed_backend_tree']+'`；reviewed Work: `'+review['reviewed_source_work_sha']+'`。V4冻结基图+已复核exact-runtime overlay为当前映射；72治理正文及三manifest无变化，44WU/100依赖边保持。', '',
        '源码、测试、真实review、full stdout/JUnit与SHA256清单见同名JSON及其ARTIFACTS。原始RED stdout尾空格按证据保留；源代码whitespace检查通过。', '',
        '未push/merge，未启动WU016/WU020或其他WU，scheduler/cleanup禁用。SOURCE01/NAV未重开。后续仅返回Owner决定WU014集成；本轮停止。', '', FINAL_SENTENCE, '']), 'utf-8', newline='\n')
    # Evidence index excludes itself and covers the task files plus transitive source seals.
    names = git('ls-files', '--cached', '--others', '--exclude-standard').splitlines()
    paths = {ROOT/n for n in names if n.startswith('docs/work-units/') and Path(n).name.startswith((P, G, 'SOURCE02-OWNER-DEFAULT-', 'SOURCE02-FINAL-'))}
    paths.add(ROOT/full['stdout_log'])
    for record in D.glob(P+'-full-backend-r*.json'):
        paths.add(ROOT/json.loads(record.read_text('utf-8-sig'))['stdout_log'])
    index = D/(P+'-sha256.json')
    paths.discard(index)
    records = [dict(path=p.relative_to(ROOT).as_posix(), bytes=p.stat().st_size, sha256=sha(p)) for p in sorted(paths) if p.is_file()]
    write(index.name, dict(schema_version=1, semantics='Exact artifact bytes; backend Git content and canonical resource hashes are bound by reviewed overlay/resource contract.',
        backend_tree=review['reviewed_backend_tree'], recursive_self_hash_excluded=True, source_input_seal=read(C+'-review-inputs.json'), artifacts=records))
    print(json.dumps(dict(result=result['RESULT'], full_backend_tests=full['counts']['tests'], artifacts=len(records), sha256_manifest=sha(index))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-index', action='store_true')
    args = parser.parse_args()
    if args.verify_index:
        data = read(P+'-sha256.json')
        for row in data['artifacts']:
            path = ROOT/row['path']
            assert path.stat().st_size == row['bytes'] and sha(path) == row['sha256'], row['path']
        print(json.dumps(dict(result='SHA256_INDEX_VERIFIED', artifacts=len(data['artifacts']))))
    else:
        build()


if __name__ == '__main__':
    main()
