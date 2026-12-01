# 本地开发与验证

本目录包含开发入口、兼容性检查和部分运维工具。以下版本表和实测记录源自 WU-001 的本地验证。当前功能、运行时版本和交付状态见[项目索引](../../PROJECT_CONTEXT.yaml)，正式服务配置见[正式单元说明](../server/formal/README.md)。

## 当前依赖审计

2026 年 12 月 1 日核对前端锁文件，`npm audit` 报告 ESLint 的间接开发依赖 `cross-spawn 7.0.6` 存在一项严重漏洞。公告涉及 Windows 批处理调用接收不可信参数的场景。`npm audit --omit=dev` 报告 0 项。 [上游漏洞公告](https://github.com/advisories/GHSA-ghv9-86vm-4v8m)

## 运行版本与锁

验证平台：Windows 11 / 10.0.26200 / AMD64。选择标准CPython（GIL），不使用机器上默认的free-threaded Python launcher。

| Runtime / dependency | Exact version |
| --- | --- |
| Python / bundled SQLite | 3.13.16 / 3.50.4 |
| Django / DRF / Waitress | 5.2.18 / 3.18.3 / 3.0.2 |
| HTTPX / APScheduler / argon2-cffi / QuantLib | 0.28.1 / 3.11.3 / 25.1.0 / 1.43 |
| pytest / pytest-django | 9.1.1 / 4.14.0 |
| Node LTS / npm | 24.21.0 / 11.19.0 |
| Vue / TypeScript / Vite / plugin-vue | 3.5.43 / 6.0.3 / 8.3.4 / 6.0.10 |
| Element Plus / ECharts | 2.14.7 / 6.1.0 |
| Vitest / Vue Test Utils / Playwright | 5.0.3 / 2.5.1 / 1.64.0 |
| vue-tsc / jsdom | 3.3.13 / 30.1.2 |
| Caddy / age | 2.11.7 / 1.3.2 |

Python dependency definition为[pyproject.toml](../../backend/pyproject.toml)：runtime与optional test分开。
[requirements.lock](../../backend/requirements.lock)锁20个runtime packages；
[requirements-test.lock](../../backend/requirements-test.lock)锁包含runtime在内的27个packages。
所有package都固定version与SHA-256，只使用binary wheels；两个lock的共享版本一致。
用pip-tools 7.6.2生成，非Poetry/PDM/uv项目管理模型。pip-audit 2.10.1仅为本地审计工具。
生成工具在初始Python3.13.7/pip25.2的隔离tool venv运行；最终应用验证使用Python3.13.16/pip26.2.1。
两次独立Windows venv安装均以`--require-hashes`成功安装相同27个package，`pip check`通过。

Frontend根dependency均固定版本；[package-lock.json](../../frontend/package-lock.json)固定完整resolution、registry URL与integrity。
`engine-strict`限制Node24。两次`npm ci`实际从lock clean install，最终lock不改写。
Native下载来源、Win/Linux不同hash见[native-runtime.json](native-runtime.json)；JSON为技术复现记录，不是新的冻结权威。
Linux artifact/source存在已核对，Linux运行测试为NOT RUN。

| Lock | SHA-256 |
| --- | --- |
| backend/requirements.lock | `1a6c84f2e7b69b5e98e7e559e93476581ef0a3e04fd204b738c7803b0e7a6361` |
| backend/requirements-test.lock | `a6a8b476674c985a15afc53e1155b1c4d408e47140b9b645d13caf5bc6b957a3` |
| frontend/package-lock.json | `651dd0393efef723632dad6796f032e979494b6d24ea6fed7895b4e0175cad4e` |

上述lock文件hash按Git中的LF内容计算；Windows checkout的CRLF转换可能改变原始文件hash，不影响lock内package hashes/integrity的安装校验。

## Windows复现与本地环境

以下路径相对本checkout。所有venv、binary、browser、dist、scratch与原始日志保持Git忽略。
最终应用venv为`backend/.venv-current`；
Node为`ops/local/.artifacts/node-v24.21.0-win-x64`；
Python base为`ops/local/.artifacts/python-3.13.16/tools`；
browser cache为`ops/local/.artifacts/playwright-browsers`。
原Python3.13.7的`backend/.venv`及tool/probe venv只为忽略的bootstrap缓存。
首次Playwright下载使用默认用户cache，随后复制到上述worktree cache；最终browser测试从worktree cache执行，共享用户cache未删除。

在新checkout中先按native JSON的官方URL取得运行包，校验SHA-256，再解压到对应忽略目录。例如Python：

```powershell
$root = (git rev-parse --show-toplevel).Trim()
$artifacts = Join-Path $root 'ops/local/.artifacts'
New-Item -ItemType Directory -Path $artifacts -Force | Out-Null
$native = Get-Content (Join-Path $root 'ops/local/native-runtime.json') -Raw | ConvertFrom-Json
$archive = Join-Path $artifacts 'python.3.13.16.zip'
Invoke-WebRequest -Uri $native.python.windows.url -OutFile $archive
if ((Get-FileHash $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $native.python.windows.sha256) {
    throw 'Python package hash mismatch'
}
Expand-Archive -LiteralPath $archive -DestinationPath (Join-Path $artifacts 'python-3.13.16')
$pythonBase = Join-Path $artifacts 'python-3.13.16/tools/python.exe'
& $pythonBase -m venv (Join-Path $root 'backend/.venv-current')
$python = Join-Path $root 'backend/.venv-current/Scripts/python.exe'
Push-Location (Join-Path $root 'backend')
& $python -m pip install --index-url https://pypi.org/simple --only-binary=:all: --require-hashes -r requirements-test.lock
& $python -m pip check
& $python manage.py check
& $python -m pytest -q -s
Pop-Location
```

Node zip同样按native JSON校验SHA-256并解压到`.artifacts`，只设置当前shell PATH：

```powershell
$nodeDir = Join-Path $artifacts 'node-v24.21.0-win-x64'
$env:PATH = $nodeDir + ';' + $env:PATH
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $artifacts 'playwright-browsers'
Push-Location (Join-Path $root 'frontend')
npm ci --registry=https://registry.npmjs.org/
npm run test -- --run
npm run build
npm exec playwright install chromium
npm run test:e2e
npm audit --json
Pop-Location
```

这些命令只建立/验证本地骨架，不承担后台服务监督。运行入口独立于Codex Desktop：

```powershell
./ops/local/dev.ps1 -Target backend
./ops/local/dev.ps1 -Target frontend
```

Backend为Waitress的`127.0.0.1:8000/alive/`，只返回`{"status":"alive"}`并禁缓存。
它不是业务API或详细health，拒绝POST/PUT/PATCH/DELETE。
Frontend为`127.0.0.1:5173`的空Vue main，无正式导航或业务页面。
退出backend用Ctrl+C，frontend可用Vite的q命令。入口不迁移DB，不启动scheduler、Caddy或collector。
设置分层入口为`PAM_ENVIRONMENT=development|test`，其他环境被拒绝；
可从OS环境读取`PAM_SECRET_KEY`，缺省仅在dev/test生成临时随机值，不将secret存入Git。
数据库backend暂为Django dummy，以阻止WU-001误创建持久业务DB；冻结SQLite路线已由独立scratch probes验证，实际persistence属于后续WU。

Caddy/age仅解压官方binary，不安装服务、CA或trust，不生成备份key：

```powershell
$Caddy = Join-Path $artifacts 'caddy-v2.11.7/caddy.exe'
$Age = Join-Path $artifacts 'age-v1.3.2/age/age.exe'
& $Caddy version
& $Caddy validate --config ./ops/local/Caddyfile.smoke --adapter caddyfile
& $Age --version
& $Age --help
```

## 实测结果与边界

2026-10-11的最终检查；完整原始输出、pip安装report与审计JSON保存在忽略的`.artifacts/wu-001`，不提交machine-specific logs。

| COMPAT | 实际检查与相关结果 | Exit / verdict |
| --- | --- | --- |
| 01 | Python3.13.16 AMD64；Django5.2.18/DRF3.18.3/Argon2/HTTPX/APScheduler导入，Argon2正确/错误口令roundtrip | pytest 0 / PASS |
| 02 | QuantLib1.43 Windows cp39-abi3 wheel；import；Date/Period；evaluationDate显式设为2026-10-12再恢复 | pytest 0 / PASS；不是债券公式验收 |
| 03 | Node24.21.0；npm ci；Vue mount+Element Plus；ECharts SVG init/dispose；type-check/build；Chromium production-build smoke | ci/test/build/E2E均0 / PASS |
| 04 | SQLite3.50.4真实临时file；DELETE；FK正反例；Decimal text/scaled；两连接200ms busy timeout；有界locked failure；释放后写入；Online Backup/integrity/FK；writer进程退出后fresh reader | pytest 0 / PASS；最终锁失败耗时0.299s |
| 05 | Django+DRF+真实Waitress；127.0.0.1随机port实发HTTP；JSON/no-store/405；关闭thread/socket并确认listener释放；含空格worktree路径 | pytest 0 / PASS |
| 06 | pytest+pytest-django 15 passed；Vitest+Vue Test Utils 2 passed；Playwright Chromium 1 passed | 各runner 0 / PASS |
| 07 | Caddy2.11.7 version/config validate；age1.3.2 version/help；archive与exe hash；对应Linux artifacts存在 | 各CLI 0 / PASS；Linux运行NOT RUN |

Test-first记录：alive route不存在时pytest为5 failed / 2 passed（exit1）；空Vue bootstrap未挂载main时Vitest为1 failed / 1 passed（exit1）。
添加最小route/main后转绿。SQLite/native library检查是用户指定的兼容性characterization，不创建业务计算测试。

开发入口另实测：backend port18501只监听127.0.0.1且GET=200；
工具发送Ctrl+C后shell exit1（中断），无残余backend listener。
frontend port18502只监听127.0.0.1且GET=200，q退出exit0。
可重复的Waitress正常生命周期由pytest的start/HTTP/clean-close验证，exit0；不把工具中断退出码写成0。

一次独立审阅发现1项Important：相对runtime路径在切目录后失效。先复现后，将Python/Node路径在版本检查前解析为绝对路径。
新增PowerShell后端入口回归：默认/绝对/相对三种参数实际运行Waitress并到达被测试预占端口的bind；
子进程按预期exit1，无背景服务，pytest整体exit0。修复前为1 failed / 2 passed，修复后3 passed。
修复后另实测相对参数port18503/18504、绝对参数port18505/18506的后端/前端HTTP均200；
后端Ctrl+C退出1，前端q退出0；退出后相关端口无listener。默认参数已在18501/18502验证。
最终整套pytest15/Vitest2/Playwright1以及类型检查、production build全部exit0。
审阅建议保留的后续边界（认证、持久业务DB、导航/优化、债券公式、TLS/备份key、Linux运行验收）不扩展到本WU；无Critical/Minor遗留。

安全检查：Python lock的27个package经pip-audit 2.10.1已知漏洞扫描为0（exit0）；
最终npm audit各severity均0（exit0）。下载使用PyPI/npm/官方Node/PSF NuGet/维护方GitHub发行页及hash校验。
无金融credentials、金融账户连接、市场业务请求、任意URL输入接口、交易、服务安装或server access。
这只是WU-001兼容性结果，不是完整release安全验收、AUTOMATED_TESTS_PASS、LOCAL_PRODUCTION_LIKE PASS或部署授权。

## 技术选择与已知提示

- TypeScript7.0.2初试build exit1：当前vue-tsc需要未被TS7导出的`typescript/lib/tsc`。
  检查实际维护方实现与TypeScript6 API兼容说明后锁定6.0.3，保留Node24/Vue3/TypeScript架构与type-check；
  重新clean install、audit、test、build、browser smoke均通过。
- Vite提示Element Plus全量bootstrap产生超过500kB的chunk；WU-001兼容性通过，正式frontend shell与bundle优化留给获授权的WU-028。
- Playwright的颜色环境提示来自NO_COLOR/FORCE_COLOR并存，未影响测试。
- Win/Linux的binary/wheel及hash分别记录，不能声称Linux runtime已执行或不同平台hash相同。

## 官方支持与安全依据

- [Python3.13.16维护/安全发布](https://www.python.org/downloads/release/python-31316/)及[官方NuGet包说明](https://docs.python.org/3.13/using/windows.html#the-nuget-org-packages)。
- [Django5.2 Python支持](https://docs.djangoproject.com/en/5.2/releases/5.2/)及[5.2.18安全发布](https://www.djangoproject.com/weblog/2026/oct/06/security-releases/)。
- [DRF支持矩阵](https://www.django-rest-framework.org/#requirements)和[release/security notes](https://www.django-rest-framework.org/community/release-notes/)；当前支持Django5.2/Python3.13，最终锁定受维护3.18.3。
- [Waitress维护与安全变更](https://docs.pylonsproject.org/projects/waitress/en/stable/)、[HTTPX registry](https://pypi.org/project/httpx/0.28.1/)、[APScheduler3.11.3](https://pypi.org/project/APScheduler/3.11.3/)、[argon2-cffi25.1.0](https://pypi.org/project/argon2-cffi/25.1.0/)。
- [QuantLib官方Windows安装](https://www.quantlib.org/install/windows-python.shtml)、[1.43 wheel metadata](https://pypi.org/pypi/QuantLib/1.43/json)；
  Windows wheel SHA-256为`61fcb95e8d7e15dfd23e83104d24ce28d45582a645e7dbce0c248216bf51913b`。
- [pytest9.1.1](https://pypi.org/project/pytest/9.1.1/)和[pytest-django4.14.0](https://pypi.org/project/pytest-django/4.14.0/)的正式package metadata与最终真实runner。
- [Node24 LTS发行与支持](https://github.com/nodejs/Release)、[正式checksums](https://nodejs.org/dist/v24.21.0/SHASUMS256.txt)。
- Frontend的正式npm metadata/engine/peer resolution由package-lock与npm ci核验：
  [Vue](https://registry.npmjs.org/vue/3.5.43)、[Element Plus](https://registry.npmjs.org/element-plus/2.14.7)、[ECharts](https://registry.npmjs.org/echarts/6.1.0)、
  [Vite](https://registry.npmjs.org/vite/8.3.4)、[plugin-vue](https://registry.npmjs.org/@vitejs/plugin-vue/6.0.10)、
  [Vitest](https://registry.npmjs.org/vitest/5.0.3)、[Vue Test Utils](https://registry.npmjs.org/@vue/test-utils/2.5.1)、
  [Playwright](https://registry.npmjs.org/@playwright/test/1.64.0)、[jsdom](https://registry.npmjs.org/jsdom/30.1.2)。
- [TypeScript6 API兼容说明](https://www.typescriptlang.org/docs/handbook/release-notes/typescript-6-0.html)及[vue-tsc维护方实现](https://github.com/vuejs/language-tools/blob/master/packages/tsc/index.ts)。
- [Caddy2.11.7官方发行](https://github.com/caddyserver/caddy/releases/tag/v2.11.7)及[age1.3.2官方发行](https://github.com/FiloSottile/age/releases/tag/v1.3.2)。

正式服务器发布、日备取回及当前核验入口见[维护与发布交接](../../docs/AI_HANDOFF.md)。
