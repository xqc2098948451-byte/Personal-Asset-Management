"""A green command count cannot conceal missing native tests or stale evidence."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from .test_frozen_requirements import release_module


def inventory():
    result = dict(schema_version=1, suites={suite: [dict(node_id=f"tests/{suite}.py::boundary[中文]",
        path=f"tests/{suite}.py", symbol="boundary", title_path=["contract", "中文"],
        parameter_id="中文", platform="linux")] for suite in ("backend", "vitest", "playwright")})
    result['suites']['playwright'][0]['title_path'].insert(0, 'app')
    return result


def complete():
    inv = inventory()
    bindings = dict(status="VERIFIED", profile="trial", execution_id="fresh-execution",
        before_sha256="a" * 64, after_sha256="a" * 64, host_verified=True,
        formal_gate1="NOT_CLAIMED", gate5="BLOCKED_INDEPENDENT_COPY", production_authorized=False,
        platform_exclusions=[])
    results = dict(status="COMPLETE", failures=[], nodes=[dict(suite=suite, node_id=rows[0]["node_id"],
        outcome="passed", duration=0.1) for suite, rows in inv["suites"].items()], commands=[dict(
        name=name, exit_code=0, signal=None, timeout=False, execution_id="fresh-execution")
        for name in ("backend", "typecheck", "lint", "build", "vitest", "playwright")])
    coverage = dict(status="COVERAGE_MAP_VALIDATED", requirements=79, retention_cases=20,
        rc02=dict(status="COMPLETE", cases=list("ABCDEFG"), layers=["domain", "api", "component", "e2e"]),
        core_nodes=[dict(suite="backend", node_id=inv["suites"]["backend"][0]["node_id"])], errors=[])
    return bindings, inv, results, coverage


def test_complete_native_sets_only_claim_trial_profile():
    report = release_module().aggregate_trial_report(*complete())
    assert report["status"] == "TRIAL_AUTOMATED_TESTS_PASS"
    assert report["formal_gate1"] == "NOT_CLAIMED"
    assert report["gate5"] == "BLOCKED_INDEPENDENT_COPY"
    assert report["production_authorized"] is False


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "extra", "killed", "timeout", "exit",
    "skipped", "xfail", "xpass", "binding", "stale", "formal_gate", "gate5", "production", "profile",
    "missing_command", "duplicate_command", "coverage", "rc02", "empty_suite", "native_failure"])
def test_incomplete_or_false_pass_fails_closed(mutation):
    bindings, inv, results, coverage = complete()
    if mutation == "missing": results["nodes"].pop()
    elif mutation == "duplicate": results["nodes"].append(deepcopy(results["nodes"][0]))
    elif mutation == "extra": results["nodes"].append(dict(results["nodes"][0], node_id="alien"))
    elif mutation == "killed": results["commands"][0]["signal"] = 9
    elif mutation == "timeout": results["commands"][0]["timeout"] = True
    elif mutation == "exit": results["commands"][0]["exit_code"] = 1
    elif mutation in ("skipped", "xfail", "xpass"): results["nodes"][0]["outcome"] = mutation
    elif mutation == "binding": bindings["after_sha256"] = "b" * 64
    elif mutation == "stale": results["commands"][0]["execution_id"] = "old-execution"
    elif mutation == "formal_gate": bindings["formal_gate1"] = "PASS"
    elif mutation == "gate5": bindings["gate5"] = "PASS"
    elif mutation == "production": bindings["production_authorized"] = True
    elif mutation == "profile": bindings["profile"] = "formal"
    elif mutation == "missing_command": results["commands"].pop()
    elif mutation == "duplicate_command": results["commands"].append(deepcopy(results["commands"][0]))
    elif mutation == "coverage": coverage["requirements"] = 78
    elif mutation == "rc02": coverage["rc02"]["cases"].pop()
    elif mutation == "empty_suite": inv["suites"]["vitest"] = []
    elif mutation == "native_failure": results["failures"].append("truncated junit")
    report = release_module().aggregate_trial_report(bindings, inv, results, coverage)
    assert report["status"] == "FAIL"
    assert report["failures"]
    if mutation == "exit": assert report["commands"][0]["exit_code"] == 1


def test_allowlisted_platform_skip_cannot_skip_core_requirement():
    bindings, inv, results, coverage = complete()
    bindings["platform_exclusions"] = [dict(suite="backend", node_id=results["nodes"][0]["node_id"],
        platform="linux", reason="Windows operator entry point")]
    results["nodes"][0]["outcome"] = "skipped"
    assert release_module().aggregate_trial_report(bindings, inv, results, coverage)["status"] == "FAIL"


def test_native_junit_exact_identity_and_missing_report_rejected(tmp_path):
    inv = inventory()
    reports = {}
    identities = {"backend": ("tests.backend", "boundary[中文]"),
        "vitest": ("tests/vitest.py", "contract > 中文"),
        "playwright": ("tests/playwright.py", "[app] contract › 中文")}
    for suite, (classname, name) in identities.items():
        report = tmp_path / (suite + ".xml")
        report.write_text(f'<testsuites><testsuite tests="1"><testcase classname="{classname}" name="{name}" time="0.1" /></testsuite></testsuites>', encoding="utf-8")
        reports[suite] = report
    native = release_module().read_native_results(inv, reports, backend_stdout=_test_native_stdout(tmp_path, inv))
    assert native["status"] == "COMPLETE"
    assert len(native["nodes"]) == 3
    reports["backend"].unlink()
    assert release_module().read_native_results(inv, reports, backend_stdout=_test_native_stdout(tmp_path, inv))["status"] == "FAIL"


@pytest.mark.parametrize("xml", ["<testsuites>",
    '<testsuites><testsuite><testcase classname="alien" name="alien" /></testsuite></testsuites>',
    '<testsuites><testsuite><testcase classname="tests.backend" name="boundary[中文]" /><testcase classname="tests.backend" name="boundary[中文]" /></testsuite></testsuites>',
    '<testsuites><testsuite><testcase classname="tests.backend" name="boundary[中文]"><skipped type="pytest.xfail" /></testcase></testsuite></testsuites>'])
def test_truncated_ambiguous_extra_and_xfail_junit_are_rejected(tmp_path, xml):
    inv = inventory()
    report = tmp_path / "backend.xml"
    report.write_text(xml, encoding="utf-8")
    result = release_module().read_native_results(inv, {"backend": report}, backend_stdout=_test_native_stdout(tmp_path, inv, "XFAIL" if "pytest.xfail" in xml else "PASSED"))
    assert result["status"] == "FAIL"


def test_unknown_junit_identity_collision_fails_instead_of_using_total(tmp_path):
    inv = inventory()
    inv["suites"]["backend"].append(dict(inv["suites"]["backend"][0],
        node_id="tests/backend.py::boundary[中文]", path="tests/backend.py"))
    result = release_module().read_native_results(inv, {}, backend_stdout=_test_native_stdout(tmp_path, inv))
    assert result["status"] == "FAIL"


def test_validate_only_cli_cannot_write_pass(tmp_path):
    module = release_module()
    result = module.aggregate_trial_report({}, inventory(), {}, {})
    assert result["status"] == "FAIL"


def test_native_collectors_preserve_unicode_newline_and_same_titles():
    module = release_module()
    backend = module.parse_pytest_inventory("tests/a.py::test_case[中文]\n\n1 test collected in 0.01s\n")
    assert backend[0]['node_id'] == 'tests/a.py::test_case[中文]'
    js = module.parse_vitest_inventory([
        {'name': '相同 > title\nline', 'file': '/repo/frontend/src/a.spec.ts'},
        {'name': '相同 > title\nline', 'file': '/repo/frontend/src/b.spec.ts'}], Path('/repo'))
    assert js[0]['node_id'] != js[1]['node_id']
    assert js[0]['title_path'] == ['相同 > title\nline']
    with pytest.raises(ValueError): module.parse_vitest_inventory([
        {'name': 'same', 'file': '/repo/frontend/src/a.spec.ts'},
        {'name': 'same', 'file': '/repo/frontend/src/a.spec.ts'}], Path('/repo'))


def test_playwright_collection_retains_project_and_nested_titles():
    rows = release_module().parse_playwright_inventory({'errors': [], 'suites': [dict(
        title='a.spec.ts', file='a.spec.ts', specs=[], suites=[dict(title='group', specs=[dict(
            title='中文\nparameter', file='a.spec.ts', tests=[dict(projectName='app')])])])]})
    assert rows[0]['title_path'] == ['app', 'group', '中文\nparameter']
    with pytest.raises(ValueError): release_module().parse_playwright_inventory({'errors': ['collection failed'], 'suites': []})


@pytest.mark.parametrize('failure', ['relative', 'outside_db', 'legacy_db', 'legacy_secret', 'existing_result', 'existing_index', 'existing_database'])
def test_release_scratch_and_environment_fail_closed(tmp_path, failure, monkeypatch):
    module = release_module()
    scratch = tmp_path / 'scratch'
    scratch.mkdir()
    env = dict(PAM_DB_PATH=str(scratch / 'default.scratch.sqlite3'), PAM_AUTH_DB_PATH='',
        PAM_ENVIRONMENT='test', DJANGO_SETTINGS_MODULE='pam.config.settings')
    if failure == 'relative': scratch = Path('relative')
    elif failure == 'outside_db': env['PAM_DB_PATH'] = str(tmp_path / 'live.sqlite3')
    elif failure == 'legacy_db': env['PAM_AUTH_DB_PATH'] = str(tmp_path / 'legacy.sqlite3')
    elif failure == 'legacy_secret': env['PAM_SECRET_KEY_FILE'] = '/production/web.env'
    elif failure == 'existing_result': (scratch / 'report.json').write_text('{"status":"PASS"}')
    elif failure == 'existing_index': (scratch / 'artifact-index.json').write_text('{"files":[]}')
    elif failure == 'existing_database': Path(env['PAM_DB_PATH']).write_bytes(b'old database')
    with pytest.raises(ValueError): module.validate_scratch_environment(scratch, env)


def test_non_linux_or_missing_attestation_is_never_host_verified(tmp_path):
    result = release_module().verify_host_attestation({}, tmp_path, 'a' * 40)
    assert result['verified'] is False
    assert result['errors']


def test_missing_manifest_binding_is_rejected_without_reading_any_db(tmp_path):
    result = release_module().verify_bindings(tmp_path, {}, tmp_path)
    assert result['status'] == 'FAIL'
    assert result['errors']


def test_runner_missing_preflight_retains_failure_and_never_runs_suite(tmp_path, monkeypatch):
    module = release_module()
    scratch = tmp_path / 'scratch'
    scratch.mkdir()
    manifest = tmp_path / 'manifest.json'
    manifest.write_text('{}')
    host = tmp_path / 'host.json'
    host.write_text('{}')
    monkeypatch.setattr(module, 'verify_bindings', lambda *a: dict(status='FAIL', errors=['missing exact RC']))
    def forbidden(*args, **kwargs): raise AssertionError('preflight failure must not launch tests')
    monkeypatch.setattr(module, '_execute', forbidden)
    assert module.run_trial_release(tmp_path, scratch, manifest, host) != 0
    report = json.loads((scratch / 'report.json').read_text())
    assert report['status'] == 'FAIL'
    assert 'missing exact RC' in report['failures']


def test_only_absolute_age_tool_paths_cross_synthetic_environment(tmp_path, monkeypatch):
    module = release_module()
    tool = tmp_path / 'synthetic-tool'
    tool.write_bytes(b'test tool executable')
    for name in ('PAM_TEST_AGE_BIN', 'PAM_TEST_AGE_KEYGEN'): monkeypatch.setenv(name, str(tool))
    monkeypatch.setenv('PAM_AGE_IDENTITY', '/private/identity.txt')
    env = module._synthetic_environment(tmp_path)
    assert env['PAM_TEST_AGE_BIN'] == str(tool)
    assert env['PAM_TEST_AGE_KEYGEN'] == str(tool)
    assert 'PAM_AGE_IDENTITY' not in env
    monkeypatch.setenv('PAM_TEST_AGE_BIN', 'relative-age')
    with pytest.raises(ValueError): module._synthetic_environment(tmp_path)


def test_platform_exclusion_requires_exact_frozen_node_and_actual_platform():
    bindings, inv, results, coverage = complete()
    coverage['core_nodes'] = []
    bindings['platform_exclusions'] = [dict(suite='backend', node_id=results['nodes'][0]['node_id'],
        platform='linux', reason='Invented exemption')]
    results['nodes'][0]['outcome'] = 'skipped'
    assert release_module().aggregate_trial_report(bindings, inv, results, coverage)['status'] == 'FAIL'


def test_release_inventory_checks_both_postgresql_distributions(tmp_path):
    module = release_module()
    backend = tmp_path / "backend"
    backend.mkdir()
    (backend / "requirements.lock").write_text("")
    (backend / "requirements-test.lock").write_text("")
    role_lock = Path(__file__).resolve().parents[2] / "requirements-postgresql.lock"
    (backend / role_lock.name).write_bytes(role_lock.read_bytes())
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    (frontend / "package-lock.json").write_text('{"packages": {}}')

    packages = {"psycopg": "3.3.9"}
    tools = dict(python="3.13.16", node="v24.21.0", npm="11.19.0", python_distributions=packages)
    assert module._dependency_inventory(tmp_path, tools)["errors"] == [
        "installed Python package differs from lock: psycopg-binary"]
    packages["psycopg_binary"] = "3.3.9"
    assert module._dependency_inventory(tmp_path, tools)["errors"] == []
    packages["psycopg"] = "3.3.8"
    assert module._dependency_inventory(tmp_path, tools)["errors"] == [
        "installed Python package differs from lock: psycopg"]


def test_dependency_inventory_rejects_wrong_missing_and_unbounded_optional():
    module = release_module()
    locked = {'node_modules/a': {'version': '1.0'}, 'node_modules/windows': {'version': '2.0', 'optional': True, 'os': ['win32']}}
    assert module.validate_js_dependencies(locked, {'node_modules/a': '1.0'}, 'linux', 'x64') == []
    assert module.validate_js_dependencies(locked, {'node_modules/a': '9.0'}, 'linux', 'x64')
    assert module.validate_js_dependencies(locked, {}, 'linux', 'x64')
    locked['node_modules/windows'].pop('os')
    assert module.validate_js_dependencies(locked, {'node_modules/a': '1.0'}, 'linux', 'x64')


def test_native_command_receipt_keeps_original_exit_and_timeout(tmp_path):
    import sys
    module = release_module()
    (tmp_path / 'logs').mkdir()
    failed = module._execute('failed', [sys.executable, '-c', 'print("native stdout"); raise SystemExit(7)'],
        tmp_path, {}, tmp_path, 'execution', timeout=5)
    assert failed['exit_code'] == 7 and failed['timeout'] is False
    assert Path(failed['stdout']).read_text().strip() == 'native stdout'
    timed = module._execute('timeout', [sys.executable, '-c', 'import time; time.sleep(60)'],
        tmp_path, {}, tmp_path, 'execution', timeout=0.2)
    assert timed['timeout'] is True and timed['exit_code'] != 0


@pytest.mark.parametrize('failure', ['timeout', 'wait_error'])
def test_linux_wait_failure_kills_owned_process_group_and_reaps(tmp_path, monkeypatch, failure):
    import signal
    import subprocess
    module = release_module()
    (tmp_path / 'logs').mkdir()
    calls = []
    monkeypatch.setattr(signal, 'SIGKILL', 9, raising=False)
    class Process:
        pid = 12345
        def wait(self, timeout=None):
            calls.append(('wait', timeout))
            if timeout is not None:
                if failure == 'timeout': raise subprocess.TimeoutExpired('synthetic', timeout)
                raise OSError('synthetic wait failure')
            return -signal.SIGKILL
    monkeypatch.setattr(module.sys, 'platform', 'linux')
    monkeypatch.setattr(module.subprocess, 'Popen', lambda *args, **kwargs: Process())
    monkeypatch.setattr(module.os, 'killpg', lambda pid, number: calls.append(('killpg', pid, number)), raising=False)
    if failure == 'wait_error':
        with pytest.raises(OSError, match='synthetic wait failure'):
            module._execute('linux-error', ['synthetic'], tmp_path, {}, tmp_path, 'execution', timeout=1)
    else:
        receipt = module._execute('linux-timeout', ['synthetic'], tmp_path, {}, tmp_path, 'execution', timeout=1)
        assert receipt['timeout'] is True and receipt['exit_code'] == -signal.SIGKILL
        assert receipt['signal'] == signal.SIGKILL
        assert Path(receipt['stdout']).is_file() and Path(receipt['stderr']).is_file()
    assert calls == [('wait', 1), ('killpg', 12345, signal.SIGKILL), ('wait', None)]


@pytest.mark.skipif(__import__('sys').platform != 'linux', reason='Linux native process-group lifecycle')
def test_linux_timeout_stops_real_descendant_and_reaps_parent(tmp_path):
    import os
    import sys
    import time
    module = release_module()
    (tmp_path / 'logs').mkdir()
    child = "import os,time,pathlib; pathlib.Path('descendant.pid').write_text(str(os.getpid())); time.sleep(60)"
    parent = "import os,pathlib,subprocess,sys,time; pathlib.Path('parent.pid').write_text(str(os.getpid())); subprocess.Popen([sys.executable,'-c',sys.argv[1]]); time.sleep(60)"
    receipt = module._execute('descendant', [sys.executable, '-c', parent, child],
        tmp_path, dict(os.environ), tmp_path, 'execution', timeout=1)
    assert receipt['timeout'] is True and receipt['exit_code'] == -9 and receipt['signal'] == 9
    pid = int((tmp_path / 'descendant.pid').read_text())
    for _ in range(100):
        state = Path(f'/proc/{pid}/stat')
        if not state.exists() or state.read_text().split(') ', 1)[1].split()[0] == 'Z': break
        time.sleep(0.01)
    else: pytest.fail('Owned descendant remains running after timeout')
    # Popen.wait has reaped the owned direct child; no zombie is left for this caller.
    with pytest.raises(ChildProcessError): os.waitpid(int((tmp_path / 'parent.pid').read_text()), os.WNOHANG)


def test_rejected_relative_scratch_never_receives_report_or_index(tmp_path, monkeypatch):
    module = release_module()
    (tmp_path / 'relative').mkdir()
    monkeypatch.chdir(tmp_path)
    assert module.run_trial_release(tmp_path, Path('relative'), tmp_path / 'absent.json', tmp_path / 'host.json') != 0
    assert list((tmp_path / 'relative').iterdir()) == []


def test_ci_loader_paths_are_canonical_closed_and_hash_actual_files(tmp_path, monkeypatch):
    import os
    module = release_module()
    root = tmp_path / 'ci-libsysroot'; libraries = root / 'usr/lib'; libraries.mkdir(parents=True)
    library = libraries / 'libsynthetic.so.1'; library.write_bytes(b'actual synthetic library bytes')
    monkeypatch.setattr(module, 'CI_LIBRARY_ROOT', root)
    value, files = module._qualified_loader_paths(str(libraries))
    assert value == str(libraries)
    assert files['usr/lib/libsynthetic.so.1']['sha256'] == module.digest(library)
    for invalid in ('', str(libraries) + os.pathsep, os.pathsep.join([str(libraries),str(libraries)]),
                    str(tmp_path), str(libraries / '../lib')):
        with pytest.raises(ValueError): module._qualified_loader_paths(invalid)
    monkeypatch.setenv('LD_LIBRARY_PATH',str(libraries))
    monkeypatch.setenv('LD_PRELOAD','/untrusted/injection.so')
    child = module._synthetic_environment(tmp_path)
    assert child['LD_LIBRARY_PATH'] == str(libraries)
    assert 'LD_PRELOAD' not in child


def test_rc_runtime_versions_and_native_caddy_bytes_must_match():
    module=release_module()
    runtime=dict(python='3.13.16',sqlite='3.50.4',django='5.2.18',drf='3.16.1',waitress='3.0.2',
        caddy='v2.11.7',caddy_binary_sha256='a'*64)
    tools=dict(python='3.13.16',sqlite='3.50.4',python_distributions={'Django':'5.2.18','djangorestframework':'3.16.1','waitress':'3.0.2'},
        caddy=dict(version='v2.11.7 h1:actual-build',binary_sha256='a'*64))
    assert module.validate_runtime_versions(runtime,tools)==[]
    runtime['caddy_binary_sha256']='b'*64
    assert module.validate_runtime_versions(runtime,tools)
    runtime['caddy_binary_sha256']='a'*64;runtime['python']='3.13.99'
    assert module.validate_runtime_versions(runtime,tools)


def test_linux_optional_native_dependencies_use_actual_libc():
    module=release_module()
    locked={'node_modules/gnu':{'version':'1','optional':True,'os':['linux'],'cpu':['x64'],'libc':['glibc']},
        'node_modules/musl':{'version':'1','optional':True,'os':['linux'],'cpu':['x64'],'libc':['musl']}}
    assert module.validate_js_dependencies(locked,{'node_modules/gnu':'1'},'linux','x64','glibc')==[]
    assert module.validate_js_dependencies(locked,{},'linux','x64','glibc')


@pytest.mark.parametrize('counter',['errors','failures'])
def test_native_root_failure_counter_cannot_contradict_passed_testcases(tmp_path,counter):
    reports={}
    identities={'backend':('tests.backend','boundary[中文]'),'vitest':('tests/vitest.py','contract > 中文'),
        'playwright':('tests/playwright.py','[app] contract › 中文')}
    for suite,(classname,name) in identities.items():
        path=tmp_path/(suite+'.xml')
        flag=f' {counter}="1"' if suite=='backend' else ''
        path.write_text(f'<testsuites{flag}><testsuite><testcase classname="{classname}" name="{name}" /></testsuite></testsuites>',encoding='utf-8')
        reports[suite]=path
    assert release_module().read_native_results(inventory(),reports,backend_stdout=_test_native_stdout(tmp_path,inventory()))['status']=='FAIL'


def test_qualification_index_never_visits_pytest_debug_subtree(tmp_path, monkeypatch):
    module = release_module()
    native = tmp_path / 'logs/backend.stdout.log'
    native.parent.mkdir(); native.write_bytes(b'real native stdout')
    native.chmod(0o600)
    debug = tmp_path / 'pytest/test_oversize_raw'
    debug.mkdir(parents=True)
    oversize = debug / 'stdout.log'
    with oversize.open('wb') as stream: stream.truncate(64 * 1024 * 1024 + 1)
    executable = debug / 'synthetic-tool'
    executable.write_bytes(b'synthetic executable fixture'); executable.chmod(0o755)
    private_tool = debug / 'private-tool'
    private_tool.write_bytes(b'synthetic private executable fixture'); private_tool.chmod(0o700)
    original_rglob, original_iterdir = Path.rglob, Path.iterdir
    def guarded_rglob(path, *args, **kwargs):
        assert path != tmp_path and not path.is_relative_to(tmp_path / 'pytest'), 'debug subtree/root recursively visited'
        return original_rglob(path, *args, **kwargs)
    def guarded_iterdir(path):
        assert path != tmp_path and not path.is_relative_to(tmp_path / 'pytest'), 'debug subtree/root enumerated'
        return original_iterdir(path)
    monkeypatch.setattr(Path, 'rglob', guarded_rglob)
    monkeypatch.setattr(Path, 'iterdir', guarded_iterdir)
    assert module._artifact_entries(tmp_path) == [dict(path='logs/backend.stdout.log',
        sha256=module.digest(native), size=len(b'real native stdout'), type='evidence')]
    assert oversize.stat().st_size == 64 * 1024 * 1024 + 1
    if __import__('os').name == 'posix':
        assert executable.stat().st_mode & 0o777 == 0o755
        assert private_tool.stat().st_mode & 0o777 == 0o700


def test_qualification_index_is_closed_to_declared_outputs_and_excludes_private_material(tmp_path):
    module = release_module()
    included = {'bindings.json', 'supplied-release-candidate.json',
        'inventory/normalized.json', 'inventory/vitest.native.json',
        'junit/backend.xml', 'junit/vitest.xml', 'junit/playwright.xml',
        *(f'fixtures/{letter}/rc02.scratch.sqlite3' for letter in 'ABCDEFG'),
        *(f'logs/{name}.{stream}.log' for name in ('collect-backend','collect-vitest','collect-playwright',
            'backend','typecheck','lint','build','vitest','playwright') for stream in ('stdout','stderr')),
        'browser-artifacts/RC02-A/actual-http.json', 'browser-artifacts/RC02-A/http.scratch.sqlite3',
        'browser-artifacts/RC02-A/public-key-sha256.json'}
    excluded = {'report.json', 'artifact-index.json', 'default.scratch.sqlite3',
        'inventory/undeclared.json', 'logs/undeclared.log', 'junit/undeclared.xml',
        'fixtures/H/rc02.scratch.sqlite3', 'fixtures/A/private-fixture.json', 'fixtures/A/unrelated.bin',
        'browser-artifacts/RC02-A/private-fixture.json', 'browser-artifacts/RC02-A/identity',
        'browser-artifacts/RC02-A/identity.txt', 'pytest/nested/stdout.log', 'unrelated/secret.txt'}
    excluded |= {'browser-artifacts/RC02-A/IDENTITY', 'browser-artifacts/RC02-A/Identity.Txt',
        'browser-artifacts/RC02-A/Private-Fixture.Json'}
    for name in included | excluded:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(b'actual retained bytes')
    entries = module._artifact_entries(tmp_path)
    assert {entry['path'] for entry in entries} == included
    assert len(entries) == len(included)
    assert [entry['path'] for entry in entries] == sorted(included)
    assert all(entry['sha256'] == module.digest(tmp_path / entry['path']) and
        entry['size'] == len(b'actual retained bytes') for entry in entries)


@pytest.mark.parametrize('fail_assertion', [False, True], ids=['success', 'assertion_failure'])
def test_permission_fault_fixture_restores_exact_directory_on_all_exits(tmp_path, monkeypatch, fail_assertion):
    """Portable cleanup control flow; OS denial/symlink boundaries are injected.

    The separate native test below proves actual nonroot POSIX permissions.
    This test calls that same body to exercise its success and failure cleanup.
    """
    from types import SimpleNamespace
    from pam.config.storage_guard import directory_bytes
    import stat
    directory = tmp_path / 'pytest/unreadable'
    link = tmp_path / 'pytest/symlink'
    observed = dict(mode=0o700, changes=[])
    original_stat, original_chmod = Path.stat, Path.chmod
    original_iterdir, original_is_symlink = Path.iterdir, Path.is_symlink
    def chmod(path, mode, *args, **kwargs):
        if path == directory:
            observed['mode'] = mode; observed['changes'].append(mode)
        else: return original_chmod(path, mode, *args, **kwargs)
    def metadata(path, *args, **kwargs):
        if path == directory: return SimpleNamespace(st_mode=stat.S_IFDIR | observed['mode'])
        return original_stat(path, *args, **kwargs)
    def enumerate_directory(path):
        if path == directory and observed['mode'] == 0: raise PermissionError('injected POSIX boundary')
        return original_iterdir(path)
    module = release_module()
    if fail_assertion:
        def failed_index(_): raise AssertionError('injected index assertion failure')
        monkeypatch.setattr(module, '_artifact_entries', failed_index)
    monkeypatch.setitem(globals(), 'release_module', lambda: module)
    monkeypatch.setattr(Path, 'chmod', chmod)
    monkeypatch.setattr(Path, 'stat', metadata)
    monkeypatch.setattr(Path, 'iterdir', enumerate_directory)
    monkeypatch.setattr(Path, 'symlink_to', lambda *args, **kwargs: None)
    monkeypatch.setattr(Path, 'is_symlink', lambda path: path == link or original_is_symlink(path))
    # Undo traversal guards installed by the called test before real accounting.
    with monkeypatch.context() as guards:
        if fail_assertion:
            with pytest.raises(AssertionError, match='injected index assertion failure'):
                test_qualification_index_ignores_real_unreadable_and_symlink_debug(tmp_path, guards, False)
        else: test_qualification_index_ignores_real_unreadable_and_symlink_debug(tmp_path, guards, False)
    assert observed['changes'] == [0o000, 0o700] and observed['mode'] == 0o700
    assert (directory / 'secret').read_bytes() == b'not qualification proof'
    assert (tmp_path / 'outside-debug/unrelated').read_bytes() == b'not qualification proof'
    assert directory_bytes(tmp_path) == len(b'native evidence') + 2 * len(b'not qualification proof')


@pytest.mark.skipif(__import__('os').name != 'posix', reason='Native Linux symlink and unreadable directory metadata')
@pytest.mark.parametrize('injected_failure', [False, True], ids=['success', 'assertion_failure'])
def test_qualification_index_ignores_real_unreadable_and_symlink_debug(tmp_path, monkeypatch, injected_failure):
    from contextlib import nullcontext
    from pam.config.storage_guard import directory_bytes
    module = release_module()
    log = tmp_path / 'logs/backend.stdout.log'; log.parent.mkdir(); log.write_bytes(b'native evidence')
    debug = tmp_path / 'pytest'; debug.mkdir()
    outside = tmp_path / 'outside-debug'; outside.mkdir()
    (outside / 'unrelated').write_bytes(b'not qualification proof')
    (debug / 'symlink').symlink_to(outside, target_is_directory=True)
    unreadable = debug / 'unreadable'; unreadable.mkdir()
    (unreadable / 'secret').write_bytes(b'not qualification proof')
    retained = {path: module.digest(path) for path in (log, outside / 'unrelated', unreadable / 'secret')}
    accounted = directory_bytes(tmp_path)
    with (pytest.raises(AssertionError, match='injected permission-test assertion') if injected_failure else nullcontext()):
        unreadable.chmod(0o000)
        try:
            assert (debug / 'symlink').is_symlink() and unreadable.stat().st_mode & 0o777 == 0
            with pytest.raises(PermissionError):
                list(unreadable.iterdir())  # Actual OS refusal, before traversal guards.
            original_iterdir, original_rglob = Path.iterdir, Path.rglob
            def guarded_iterdir(path):
                assert not path.is_relative_to(debug), 'pytest directory must not be enumerated'
                return original_iterdir(path)
            def guarded_rglob(path, *args, **kwargs):
                assert path != tmp_path and not path.is_relative_to(debug), 'pytest must not be recursively scanned'
                return original_rglob(path, *args, **kwargs)
            monkeypatch.setattr(Path, 'iterdir', guarded_iterdir)
            monkeypatch.setattr(Path, 'rglob', guarded_rglob)
            assert [row['path'] for row in module._artifact_entries(tmp_path)] == ['logs/backend.stdout.log']
            assert (debug / 'symlink').is_symlink() and unreadable.stat().st_mode & 0o777 == 0
            if injected_failure: raise AssertionError('injected permission-test assertion')
        finally:
            unreadable.chmod(0o700)  # End only this test-owned temporary permission fault.
    assert unreadable.stat().st_mode & 0o777 == 0o700
    assert (debug / 'symlink').is_symlink()
    assert {path: module.digest(path) for path in retained} == retained
    assert directory_bytes(tmp_path) == accounted


@pytest.fixture
def kernel_view(monkeypatch):
    """Linux syscall boundary injection only; this is not native POSIX proof.

    All cgroup parsing, identity checks, selection and limit validation run in
    production code. The Windows development host cannot open Linux proc FDs.
    """
    import os
    import posixpath
    import stat
    from types import SimpleNamespace
    module = release_module()
    state = SimpleNamespace(direct=False, uid=1006, owner=1006, namespace=77,
        membership='/user.slice/trial.scope', start='12345', filesystem=0x63677270,
        mount_root='/', mount_id='31', fd_mount_id='31', fake_control=None,
        files={'memory.max': b'671088640\n', 'cpu.max': b'100000 100000\n', 'pids.max': b'128\n'},
        opened=[], closed=[], snapshots=0, drift=None, direct_children=[], missing_direct=False,
        view_membership='/user.slice/session-42.scope', view_uid=1006, duplicate_mount=False,
        duplicate_membership=False, symlink_directory=False, nested_mount=False, control_mount=False)
    descriptors = {}
    next_fd = 100
    def open_fd(path, flags, *, dir_fd=None):
        nonlocal next_fd
        if dir_fd is not None: path = posixpath.join(descriptors[dir_fd][0], path)
        path = str(path)
        if path == '/sys/fs/cgroup' and state.missing_direct: raise FileNotFoundError(path)
        if path.startswith('/proc/999/root'):
            path = '/bridge' + path[len('/proc/999/root'):]
        if path.startswith('/proc/100/root'):
            path = path[len('/proc/100/root'):] or '/'
        if state.fake_control and path.endswith('/' + state.fake_control) and flags & 0x20000:
            raise OSError('symlink control rejected by O_NOFOLLOW')
        if state.symlink_directory and path.endswith('/trial.scope') and flags & 0x20000:
            raise OSError('symlink membership directory rejected by O_NOFOLLOW')
        is_directory = bool(flags & 0x10000)
        data = b''
        if not is_directory:
            if path.endswith('/stat'):
                state.snapshots += 1
                if state.snapshots >= 3:
                    if state.drift == 'pid': state.start = '54321'
                    elif state.drift == 'membership': state.membership = '/other.scope'
                    elif state.drift == 'namespace': state.namespace = 88
                    elif state.drift == 'owner': state.owner = 1007
                data = ('999 (host launch shell) S ' + '0 ' * 18 + state.start + '\n').encode()
            elif path.endswith('/status'):
                proc_uid = state.view_uid if path == '/proc/999/status' else 1006
                data = ('Name:\tlaunch\nUid:\t' + '\t'.join([str(proc_uid)] * 4) + '\n').encode()
            elif path.endswith('/cgroup'):
                data = ('0::' + (state.view_membership if path == '/proc/999/cgroup' else state.membership) + '\n').encode()
                if state.duplicate_membership: data += data
            elif path.endswith('/mountinfo'):
                data = (f'{state.mount_id} 20 0:28 {state.mount_root} /sys/fs/cgroup rw - cgroup2 cgroup rw\n').encode()
                if state.duplicate_mount: data += data
            elif '/fdinfo/' in path:
                target = descriptors[int(path.rsplit('/', 1)[1])][0]
                identity = ('32' if (state.nested_mount and target.endswith('/trial.scope')) or
                    (state.control_mount and target.endswith('/memory.max')) else state.fd_mount_id)
                data = ('pos:\t0\nmnt_id:\t' + identity + '\n').encode()
            else:
                name = posixpath.basename(path)
                if name not in state.files: raise FileNotFoundError(path)
                data = state.files[name]
        next_fd += 1
        descriptors[next_fd] = [path, data, is_directory]
        state.opened.append((path, flags))
        return next_fd
    def metadata(path, *, dir_fd=None, follow_symlinks=True):
        if dir_fd is not None: path = posixpath.join(descriptors[dir_fd][0], path)
        if str(path).endswith('/ns/cgroup'):
            return SimpleNamespace(st_ino=state.namespace, st_dev=2)
        return SimpleNamespace(st_uid=state.owner, st_dev=1, st_ino=int(str(path).split('/')[-1]), st_mode=stat.S_IFDIR)
    def fstat(fd):
        path, _, directory = descriptors[fd]
        return SimpleNamespace(st_uid=state.owner, st_dev=1,
            st_ino=int(path.split('/')[-1]) if path in ('/proc/100', '/proc/999') else 400,
            st_mode=stat.S_IFDIR if directory else stat.S_IFREG)
    def read(fd, size):
        result = descriptors[fd][1][:size]
        descriptors[fd][1] = descriptors[fd][1][size:]
        return result
    def close(fd):
        state.closed.append(fd)
        del descriptors[fd]
    def filesystem(fd):
        path = descriptors[fd][0]
        if path in ('/proc/100', '/proc/999'): return 0x9fa0
        if path.startswith('/bridge'): return state.filesystem
        return 0x63677270 if state.direct else 0x01021994
    fake_os = SimpleNamespace(**{key: getattr(os, key) for key in dir(os)})
    fake_os.open, fake_os.read, fake_os.close = open_fd, read, close
    fake_os.fstat, fake_os.stat = fstat, metadata
    fake_os.getuid = fake_os.geteuid = lambda: state.uid
    fake_os.getpid = lambda: 100
    fake_os.listdir = lambda fd: state.direct_children
    fake_os.O_DIRECTORY, fake_os.O_NOFOLLOW = 0x10000, 0x20000
    fake_os.O_NONBLOCK = 0x40000
    fake_os.environ = {}
    monkeypatch.setattr(module, 'os', fake_os)
    monkeypatch.setattr(module, '_linux_filesystem_type', filesystem, raising=False)
    return module, state, descriptors


def test_kernel_cgroup_view_reads_actual_controls_through_pinned_bridge(kernel_view):
    module, state, descriptors = kernel_view
    module.os.environ['PAM_TEST_CGROUP_VIEW_PID'] = '999'
    assert module._observe_cgroup_limits() == ('/user.slice/trial.scope', dict(
        memory_max_bytes=671088640, cpu_quota_percent=100, tasks_max=128))
    assert any(path == '/bridge/sys/fs/cgroup/user.slice/trial.scope/memory.max' for path, _ in state.opened)
    assert not descriptors
    assert all(flags & (module.os.O_WRONLY | module.os.O_RDWR) == 0 for _, flags in state.opened)


def test_kernel_cgroup_view_prefers_present_direct_mount(kernel_view):
    module, state, descriptors = kernel_view
    state.direct = True
    assert module._observe_cgroup_limits()[1]['memory_max_bytes'] == 671088640
    assert any(path == '/sys/fs/cgroup/user.slice/trial.scope/memory.max' for path, _ in state.opened)
    assert not descriptors


@pytest.mark.parametrize('pid', ['', '0', '-1', '1.0', '../999', ' 999', '999\n', '01', '9' * 30])
def test_kernel_cgroup_view_rejects_invalid_explicit_pid(kernel_view, pid):
    module, state, descriptors = kernel_view
    state.direct = True
    module.os.environ['PAM_TEST_CGROUP_VIEW_PID'] = pid
    with pytest.raises(ValueError): module._observe_cgroup_limits()
    assert not descriptors


@pytest.mark.parametrize('fault', ['filesystem', 'owner', 'namespace', 'mount_root', 'mount_id',
    'pid_drift', 'membership_drift', 'namespace_drift', 'owner_drift', 'traversal', 'symlink',
    'memory_unbounded', 'cpu_unbounded', 'tasks_unbounded', 'zero', 'negative', 'huge', 'extra_cpu', 'oversized',
    'view_uid', 'duplicate_mount', 'duplicate_membership', 'symlink_directory', 'empty_path', 'relative_path',
    'nested_mount', 'control_mount'])
def test_kernel_cgroup_view_rejects_fabrication_and_observation_drift(kernel_view, fault):
    module, state, descriptors = kernel_view
    module.os.environ['PAM_TEST_CGROUP_VIEW_PID'] = '999'
    if fault == 'filesystem': state.filesystem = 0x01021994
    elif fault == 'owner': state.owner = 1007
    elif fault == 'namespace':
        original = module.os.stat
        module.os.stat = lambda path, **kw: (__import__('types').SimpleNamespace(st_ino=88, st_dev=2)
            if kw.get('dir_fd') and str(path) == 'ns/cgroup' and
            any(p == '/proc/999' for p, _ in state.opened) else original(path, **kw))
    elif fault == 'mount_root': state.mount_root = '/unrelated'
    elif fault == 'mount_id': state.fd_mount_id = '32'
    elif fault.endswith('_drift'): state.drift = fault.removesuffix('_drift')
    elif fault == 'traversal': state.membership = '/user.slice/../trial.scope'
    elif fault == 'symlink': state.fake_control = 'memory.max'
    elif fault == 'memory_unbounded': state.files['memory.max'] = b'max\n'
    elif fault == 'cpu_unbounded': state.files['cpu.max'] = b'max 100000\n'
    elif fault == 'tasks_unbounded': state.files['pids.max'] = b'max\n'
    elif fault == 'zero': state.files['cpu.max'] = b'100000 0\n'
    elif fault == 'negative': state.files['pids.max'] = b'-128\n'
    elif fault == 'huge': state.files['memory.max'] = b'9223372036854775808\n'
    elif fault == 'extra_cpu': state.files['cpu.max'] = b'100000 100000 100000\n'
    elif fault == 'oversized': state.files['pids.max'] = b'1' * 5000
    elif fault == 'view_uid': state.view_uid = 1007
    elif fault in ('duplicate_mount', 'duplicate_membership', 'symlink_directory', 'nested_mount', 'control_mount'): setattr(state, fault, True)
    elif fault == 'empty_path': state.membership = ''
    elif fault == 'relative_path': state.membership = 'user.slice/trial.scope'
    with pytest.raises((ValueError, OSError)): module._observe_cgroup_limits()
    assert not descriptors


def test_kernel_cgroup_view_requires_bridge_when_direct_view_absent(kernel_view):
    module, _, descriptors = kernel_view
    with pytest.raises(ValueError): module._observe_cgroup_limits()
    assert not descriptors


def test_kernel_cgroup_view_supports_missing_direct_directory(kernel_view):
    module, state, descriptors = kernel_view
    state.missing_direct = True
    module.os.environ['PAM_TEST_CGROUP_VIEW_PID'] = '999'
    assert module._observe_cgroup_limits()[1]['tasks_max'] == 128
    assert not descriptors


def test_kernel_cgroup_view_rejects_membership_change_between_direct_and_bridge(kernel_view, monkeypatch):
    module, _, _ = kernel_view
    module.os.environ['PAM_TEST_CGROUP_VIEW_PID'] = '999'
    limits = dict(memory_max_bytes=671088640, cpu_quota_percent=100, tasks_max=128)
    observations = iter([('/first.scope', limits), ('/second.scope', limits)])
    monkeypatch.setattr(module, '_read_kernel_cgroup', lambda *args: next(observations))
    with pytest.raises(ValueError): module._observe_cgroup_limits()


def test_kernel_cgroup_view_invalid_bridge_fails_even_with_direct_mount(kernel_view):
    module, state, descriptors = kernel_view
    state.direct, state.filesystem = True, 0x01021994
    module.os.environ['PAM_TEST_CGROUP_VIEW_PID'] = '999'
    with pytest.raises(ValueError): module._observe_cgroup_limits()
    assert not descriptors


def test_kernel_cgroup_view_mount_root_resolves_kernel_membership_suffix(kernel_view):
    module, state, descriptors = kernel_view
    state.mount_root = '/user.slice'
    module.os.environ['PAM_TEST_CGROUP_VIEW_PID'] = '999'
    assert module._observe_cgroup_limits()[0] == '/user.slice/trial.scope'
    assert any(path == '/bridge/sys/fs/cgroup/trial.scope/cpu.max' for path, _ in state.opened)
    assert not descriptors


@pytest.mark.parametrize('field,value', [('memory_max_bytes', 1342177280), ('cpu_quota_percent', 200), ('tasks_max', 256)])
def test_host_verification_uses_observed_kernel_limits_and_rejects_supplied_mismatch(kernel_view, tmp_path, monkeypatch, field, value):
    module, state, _ = kernel_view
    module.os.environ['PAM_TEST_CGROUP_VIEW_PID'] = '999'
    monkeypatch.setattr(module.sys, 'platform', 'linux')
    module.os.readlink = lambda path: 'net:[4026532223]'
    original = Path.read_text
    def read_text(path, *args, **kwargs):
        if str(path).replace('\\', '/') in ('/proc/net/route', '/proc/net/ipv6_route'):
            return 'Iface Destination Gateway Flags\n' if path.name == 'route' else ''
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'read_text', read_text)
    attestation = dict(execution_id='kernel-observation', linux_namespace_id=4026532223,
        default_route=False, uid=1006, resource_limits=dict(memory_max_bytes=671088640,
        cpu_quota_percent=100, tasks_max=128), tool_versions={'python': '3.13'},
        scratch_root=str(tmp_path), source_commit='a' * 40, recorded_at='2026-10-28T00:00:00Z')
    valid = module.verify_host_attestation(attestation, tmp_path, 'a' * 40)
    assert valid['verified'] is True and valid['actual']['cgroup'] == '/user.slice/trial.scope'
    attestation['resource_limits'][field] = value
    invalid = module.verify_host_attestation(attestation, tmp_path, 'a' * 40)
    assert invalid['verified'] is False
    assert invalid['actual']['resource_limits']['memory_max_bytes'] == 671088640
    assert 'actual host resource_limits differs from root attestation' in invalid['errors']


def test_kernel_cgroup_bridge_authority_does_not_cross_synthetic_environment(tmp_path, monkeypatch):
    monkeypatch.setenv('PAM_TEST_CGROUP_VIEW_PID', '999')
    assert 'PAM_TEST_CGROUP_VIEW_PID' not in release_module()._synthetic_environment(tmp_path)


@pytest.mark.skipif(__import__('sys').platform != 'linux', reason='Native Linux fstatfs syscall smoke')
def test_linux_fstatfs_observes_real_proc_kernel_filesystem():
    import os
    module = release_module()
    descriptor = os.open('/proc/' + str(os.getpid()), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        assert module._linux_filesystem_type(descriptor) == 0x9fa0
    finally:
        os.close(descriptor)


@pytest.mark.parametrize('inherited', [None, {
    'NODE_OPTIONS': '--require=/untrusted/inject.cjs --v8-pool-size=128',
    'UV_THREADPOOL_SIZE': '1024',
}])
def test_synthetic_node_workers_are_bounded_without_mutating_parent(tmp_path, monkeypatch, inherited):
    import os
    for key in ('NODE_OPTIONS', 'UV_THREADPOOL_SIZE'):
        if inherited is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, inherited[key])
    parent = dict(os.environ)
    child = release_module()._synthetic_environment(tmp_path)
    assert child['UV_THREADPOOL_SIZE'] == '1'
    assert child['NODE_OPTIONS'] == '--v8-pool-size=1'
    assert dict(os.environ) == parent


def test_native_node_child_uses_bounded_workers_with_compatible_receipt(tmp_path, monkeypatch):
    module = release_module()
    monkeypatch.setenv('NODE_OPTIONS', '--require=/untrusted/inject.cjs --v8-pool-size=128')
    monkeypatch.setenv('UV_THREADPOOL_SIZE', '1024')
    (tmp_path / 'logs').mkdir()
    script = ('console.log(JSON.stringify({uv:process.env.UV_THREADPOOL_SIZE,'
        'options:process.env.NODE_OPTIONS,allowed:process.allowedNodeEnvironmentFlags.has("--v8-pool-size")}))')
    receipt = module._execute('bounded-node', [module._node_command(), '-e', script], tmp_path,
        module._synthetic_environment(tmp_path), tmp_path, 'bounded-node-local', timeout=10)
    assert receipt['exit_code'] == 0 and receipt['signal'] is None and receipt['timeout'] is False
    observed = json.loads(Path(receipt['stdout']).read_text(encoding='utf-8'))
    assert observed == {'uv': '1', 'options': '--v8-pool-size=1', 'allowed': True}
    assert set(receipt['synthetic_env']) == {'PAM_ENVIRONMENT', 'DJANGO_SETTINGS_MODULE', 'PAM_DB_PATH',
        'PAM_AUTH_DB_PATH', 'PAM_RELEASE_FIXTURE_ROOT', 'PAM_TRANSPORT_MODE', 'PAM_TEST_AGE_BIN', 'PAM_TEST_AGE_KEYGEN'}
    assert receipt['stdout_sha256'] == module.digest(receipt['stdout'])
    assert Path(receipt['stderr']).read_bytes() == b''


def test_binding_records_fixed_node_worker_environment(tmp_path, monkeypatch):
    module = release_module()
    for name in ('ops/server/release-candidate.schema.json', 'backend/requirements-test.lock',
            'docs/implementation/evidence/WU-041/requirements-test-map.json', 'backend/pam/config/settings.py'):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('{}', encoding='utf-8')
    (tmp_path / 'docs/implementation/evidence/WU-041/frozen-governance.json').write_text(json.dumps({
        'source_governance_commit': 'c' * 40, 'files_sha256': {}}), encoding='utf-8')
    source = {'backend_commit': 'a' * 40}
    monkeypatch.setattr(module, 'source_bindings', lambda repo: source)
    monkeypatch.setattr(module, '_git', lambda repo, *args: '' if args[0] == 'status' else
        'backend/pam/config/settings.py\0' if args[0] == 'ls-files' else 'b' * 40)
    monkeypatch.setattr(module, 'current_tool_versions', lambda: {})
    monkeypatch.setattr(module, '_dependency_inventory', lambda *args: {'errors': []})
    monkeypatch.setattr(module, 'validate_runtime_versions', lambda *args: [])
    monkeypatch.setattr(module, 'validate_governance_evidence', lambda *args: {'errors': []})
    bound = module.verify_bindings(tmp_path, {'source': source, 'runtime': {}}, tmp_path)
    assert bound['status'] == 'VERIFIED', bound['errors']
    assert bound['synthetic_config']['node_worker_environment'] == {
        'UV_THREADPOOL_SIZE': '1', 'NODE_OPTIONS': '--v8-pool-size=1'}


@pytest.mark.parametrize('node_id,expected', [
    ('tests/collector/test_official_transport.py::test_gate[::1]',
     ('tests.collector.test_official_transport', 'test_gate[::1]')),
    ('tests/test_ipv6.py::TestGate::test_address[https://[2001:db8::1]:443/a::b]',
     ('tests.test_ipv6.TestGate', 'test_address[https://[2001:db8::1]:443/a::b]')),
])
def test_native_identity_preserves_parameter_hierarchy_separators(node_id, expected):
    assert release_module()._native_identity('backend', {'node_id': node_id}) == expected


@pytest.mark.parametrize('label', ['xpass', 'xpassed-0'])
def test_native_passed_xpass_labels_are_not_outcomes(tmp_path, label):
    from xml.etree import ElementTree as ET
    module = release_module(); inv = inventory(); reports = {}
    for suite, rows in inv['suites'].items():
        if suite == 'backend':
            rows[0]['node_id'] = f'tests/test_xpass.py::test_boundary[{label}]'
        root = ET.Element('testsuite')
        classname, name = module._native_identity(suite, rows[0])
        ET.SubElement(root, 'testcase', classname=classname, name=name)
        reports[suite] = tmp_path / (suite + '.xml')
        ET.ElementTree(root).write(reports[suite], encoding='utf-8')
    native = module.read_native_results(inv, reports, backend_stdout=_test_native_stdout(tmp_path, inv))
    assert native['status'] == 'COMPLETE', native['failures']
    assert {row['outcome'] for row in native['nodes']} == {'passed'}


@pytest.mark.parametrize('marker,body,label,want', [
    ('', 'pass', '::1', 'passed'),
    ('', 'pass', 'xpassed-0', 'passed'),
    ('@pytest.mark.xfail(reason="expected", strict=True)', 'assert False', 'ordinary', 'xfail'),
    ('@pytest.mark.xfail(reason="expected", strict=True)', 'pass', 'ordinary', 'failed'),
    ('@pytest.mark.xfail(reason="expected", strict=False)', 'pass', 'ordinary', 'xpass'),
])
def test_native_pytest_outcomes_require_real_status(tmp_path, marker, body, label, want):
    import os
    import subprocess
    import sys
    module = release_module(); inv = inventory()
    (tmp_path / 'pytest.ini').write_text('[pytest]\nxfail_strict=true\n', encoding='utf-8')
    (tmp_path / 'test_actual.py').write_text(
        f'import pytest\n{marker}\n@pytest.mark.parametrize("value", [{label!r}])\n'
        f'def test_actual(value):\n    {body}\n', encoding='utf-8')
    stdout = tmp_path / 'backend.stdout.log'; stderr = tmp_path / 'backend.stderr.log'
    env = {k: v for k, v in os.environ.items() if not k.startswith('PYTEST_')}
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', PYTHONUTF8='1')
    with stdout.open('xb') as out, stderr.open('xb') as err:
        child = subprocess.run([sys.executable, '-m', 'pytest', '-vv', '-p', 'no:cacheprovider',
            '--color=no', '--junitxml=backend.xml', 'test_actual.py'], cwd=tmp_path,
            env=env, stdout=out, stderr=err, timeout=30)
    assert child.returncode == (1 if want == 'failed' else 0)
    inv['suites']['backend'][0]['node_id'] = f'test_actual.py::test_actual[{label}]'
    reports = {'backend': tmp_path / 'backend.xml'}
    for suite, classname, name in [('vitest', 'tests/vitest.py', 'contract > 中文'),
                                    ('playwright', 'tests/playwright.py', '[app] contract › 中文')]:
        reports[suite] = tmp_path / (suite + '.xml')
        reports[suite].write_text(f'<testsuite><testcase classname="{classname}" name="{name}" /></testsuite>', encoding='utf-8')
    native = module.read_native_results(inv, reports, backend_stdout=stdout)
    assert native['status'] == ('COMPLETE' if want == 'passed' else 'FAIL'), native
    assert next(row['outcome'] for row in native['nodes'] if row['suite'] == 'backend') == want


def test_generated_json_is_compact_lossless_and_exclusive(tmp_path):
    payload = {'results': [{'node_id': '中文[::xpass]', 'outcome': 'passed'}] * 100}
    path = tmp_path / 'report.json'
    release_module()._write_json(path, payload)
    raw = path.read_bytes()
    assert json.loads(raw) == payload
    assert len(raw) == len(json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
    with pytest.raises(FileExistsError): release_module()._write_json(path, {})


def _test_native_stdout(tmp_path, inv, status='PASSED'):
    path = tmp_path / 'synthetic-native.stdout.log'
    path.write_text('\n'.join(row['node_id'] + ' ' + status + ' [100%]'
        for row in inv['suites']['backend']), encoding='utf-8')
    return path


@pytest.mark.parametrize('fault', ['missing', 'empty', 'duplicate', 'extra', 'contradiction', 'xpass'])
def test_native_terminal_proof_fails_closed(tmp_path, fault):
    module = release_module(); inv = inventory(); reports = {}
    for suite, classname, name in [('backend', 'tests.backend', 'boundary[中文]'),
            ('vitest', 'tests/vitest.py', 'contract > 中文'),
            ('playwright', 'tests/playwright.py', '[app] contract › 中文')]:
        path = tmp_path / (suite + '.xml')
        path.write_text(f'<testsuite><testcase classname="{classname}" name="{name}" /></testsuite>', encoding='utf-8')
        reports[suite] = path
    stdout = _test_native_stdout(tmp_path, inv)
    raw = stdout.read_text(encoding='utf-8')
    if fault == 'missing': stdout = None
    elif fault == 'empty': stdout.write_text('', encoding='utf-8')
    elif fault == 'duplicate': stdout.write_text(raw + '\n' + raw, encoding='utf-8')
    elif fault == 'extra': stdout.write_text(raw + '\ntests/alien.py::test_extra PASSED [100%]', encoding='utf-8')
    elif fault == 'contradiction': stdout.write_text(raw.replace(' PASSED ', ' SKIPPED '), encoding='utf-8')
    elif fault == 'xpass': stdout.write_text(raw.replace(' PASSED ', ' XPASS '), encoding='utf-8')
    native = module.read_native_results(inv, reports, backend_stdout=stdout)
    assert native['status'] == 'FAIL', native
    assert any(item.startswith('backend:') for item in native['failures'])


def test_native_terminal_status_text_inside_parameter_is_only_identity(tmp_path):
    rows = [{'node_id': 'tests/test_xpass.py::TestBase::test_value[ XPASS (reason) ::1 PASSED ]'}]
    stdout = tmp_path / 'native.stdout.log'
    stdout.write_text(rows[0]['node_id'] + ' <- tests/base.py PASSED [100%]\n', encoding='utf-8')
    assert release_module()._pytest_terminal_outcomes(rows, stdout) == {rows[0]['node_id']: 'passed'}
