# Strategy autosave browser verification

2026-11-09。仅替换过时的策略页面 Playwright 用例并添加独立配置；未改产品实现或 History。

## Result

最新版定向运行 **2 passed / 0 skipped / 0 unexpected / 0 flaky**，18.77 秒；开始时间 `2026-11-09T04:51:58.218Z`。测试文件和配置的 ESLint、`git diff --check` 通过。

- 连续编辑目标久期 `2.4`、下限 `1`、上限 `3`：停止输入后自动使用真实 preview/confirm API；500ms 中途没有 POST、current 未变化，随后超过 900ms 后 current 实际前移，保存为 schema3。只新增一个策略版本，只有一次 preview 和一次发布 POST。输入焦点、同一 input/details DOM、展开状态、输入值和滚动位置保留；旧版本完整 DTO 通过只读 GET 校验保持不变。页面没有手动保存或策略历史前端入口。
- 非法配对下限/上限：1100ms 后保留草稿和上一份已应用版本，版本数量不变、无 POST，折叠标题仍提示输入异常。补齐目标 `5`、下限 `4`、上限 `6` 后自动保存一次，schema3 与旧版本不变性再次校验，输入焦点与 DOM 保持。

两个用例保留现有 Django 迁移、合成 Owner、独立 `strategy.scratch.sqlite3` 和 Waitress fixture；没有 API stub、`page.route` 或生产数据。配对用例显式建立自己的上下限草稿，不依赖上一用例的保存值。

## Reproduction

在仓库根目录，使用本轮实际运行环境：

```powershell
$env:PAM_TEST_PYTHON='D:/Asset Manage/Personal-Asset-Management/backend/.venv-current/Scripts/python.exe'
$env:PLAYWRIGHT_BROWSERS_PATH='C:/Users/xqc/AppData/Local/ms-playwright'
& 'C:/Users/xqc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe' frontend/node_modules/@playwright/test/cli.js test --config frontend/playwright.strategy.config.ts
```

专用配置只运行 `frontend/tests/strategy.spec.ts`，Node 24 启动 Vite `127.0.0.1:4188`，既有 Vite proxy 指向本测试启动的 `127.0.0.1:8000` Waitress。运行前检查 8000；若已占用则报错，不结束既有进程。Vite 禁止复用现有服务，未使用另一组浏览器检查的 4177。

结束后仅清理本 fixture 持有的 Waitress PID/子进程和 Playwright 自己的 Vite；已复核 8000、4188 无监听。合成 scratch 数据留在忽略的 `ops/local/.artifacts/strategy-inline-*` 中，不进入产品数据库。

本地输出（Git 忽略，不作为已发布证据）：

- `frontend/test-results/strategy-autosave/results.json`
- `frontend/test-results/strategy-autosave/strategy-continuous-edits--846aa--focused-DOM-and-disclosure/strategy-autosaved-schema3.png`
- `frontend/test-results/strategy-autosave/strategy-invalid-paired-li-a850c-entire-interval-is-repaired/strategy-repaired-paired-draft.png`

本次没有重跑全量、产品构建或真实用户流程；通过结论限定于上述隔离 API 浏览器用例。
