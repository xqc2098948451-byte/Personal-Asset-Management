# Whole-source review 集中修复报告

日期：2026-11-08。实现者：gold_task4_prepare。授权基线：`ca574e95d5dba48caa8f96ffdfcf5d6c98cdbe30`。本轮只修复 whole-source-review-report.md 的 I1–I4；未执行主机、网络、来源 HTTP、迁移、初采、备份、crypto、清理或关机。

## 变更与边界

- I1：gold_store.identity_from_report 对唯一 BASE 160719 使用独立的严格分支：基金主代码、交易代码各唯一且精确；明确人民币计价/记账本位币声明；未分级报告六列业绩区块与数字绑定。拒绝错代码、非人民币声明、字母类别或外币表头。没有伪造 A 类，未放宽其他字母份额。新增 BASE collector 发布 PROFILE/RETURN 后，实际 archive.validate_originals 回放同一原文成功。BASE 报告正例为合成合同 fixture，不能冒称已取得真实 160719 报告。
- I2：仅黄金 pool decoder 的 legal_fee_excerpt 接受 null 或最多 20000 Unicode 字符，保持共享 text、decimal 解码器不变；null 展示“费用条款待核验”，其他黄金数值仍显示。覆盖 16385、20000、20000 非 BMP 字符和超长/错误类型；后端实际 FEE revision/pool 覆盖 null 与 20000 字符。
- I3：费用/报告文档缓存必须有同 lane、同完整 request_key 的 FEE_PARSED/REPORT_PARSED 成功终态；SGE 必须有同精确端点 key 的 BENCHMARK_PARSED 成功终态。PRESENT 仅证明原文已归档，失败 200 原文不再成为永久缓存。失败原文、attempt、result 均保留，文档解析/获取失败记录一小时退避，get 检查该 key 的退避；既有 same-slot claim、fee parent/day cap、全局 host/PDF/initial 预算不变。退避后下一合法槽位可请求同批准 URL，SGE 已验证另一端可复用。只在已验证文档版本之间保留 immutable conflict 检查。
- I4：新增 gold_returns.parse_report_catalogue 黄金专属入口，先核对官方详情 sp_fundCode/sp_fundName、两条精确父基金 FB030/FB010 导航、各自 table_width/m-table3 结构和逐链接 URL/日期/报告标题，再调用共享 parser 提取完整季度/年度报告。仅明确空目录标记可产生 NOT_DISCLOSED；maintenance、裸空 table、错父基金、结构变更、损坏标题/日期均记录 CATALOG_INVALID 并保留原文。共享基金目录 parser 未改。4 份存档官方详情结构均通过。

未修改已批准来源、固定 S/E、资源包络、000307 复用路径、旧调度定义、迁移或其他基金池。M1 历史扫描与 M2 已知构建警告按 Root 指令不扩范围。

## RED / GREEN 原始证据

所有原始输出保存在本报告同目录 `whole-source-fix-*.log`；没有覆盖 RED 输出。

1. 首次后端 RED：`whole-source-fix-red-backend.log`，10 failed / 6 passed；前端 RED：`whole-source-fix-red-frontend.log`，4 failed / 14 passed。
2. 首次新增扩展用例的中间运行 `whole-source-fix-green1-backend.log` 为 1 failed / 20 passed / 2 errors，**不是成功证据**：新费用 JSON fixture 缺 reportCode/tableName、SGE fixture 原先只有三列而生产要求六列；超长参数自动 test ID 又触发 Windows 32767 字符环境变量上限。已补齐真实合同字段和六列表头、使用短 ids。为避免把 fixture 错误当产品 RED，使用 Git 基线原始 `_Run.get` / `_run_benchmarks` 在独立 Python 进程内替换后重新运行已纠正四个缓存用例：`whole-source-fix-red-cache-corrected-fixtures.log`，**4 failed / 18 deselected**；无文件回退/覆盖。
3. 后端 GREEN：`whole-source-fix-green2-backend.log`，**71 passed in 23.26s**。范围仅新 review fixes、gold_data、gold_funds 三文件，含实际 BASE archive 回放；未运行既有 operations 47、98 项组合或全量。
4. 最后增加损坏标题/日期两边界并加严目录非完整标题判定，仅重跑相关目录用例：`whole-source-fix-green-final-catalogue.log`，**12 passed / 12 deselected in 7.23s**。与上项合计 73 个不同后端用例得到相应 GREEN，未冒称最终整套再次运行。
5. 前端最终 `whole-source-fix-green-final-frontend.log`：**19 passed in 2.88s**。此前 18 项 GREEN 也保留。
6. `whole-source-fix-typecheck.log`：vue-tsc --noEmit exit 0（空输出）；`whole-source-fix-build.log`：vite build exit 0，2330 modules，3.14s。仅既有 500kB chunk warning 及 plugin timings 提示，未新增依赖。Node 使用已固定的 24.22.1。
7. `git diff --check` exit 0；仅工作区现有 LF→CRLF 提示，无 whitespace error。

## 精确命令

以下在 `D:/PAMDIV/backend` 执行，输出分别定向到上述同名日志：

```powershell
& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest tests/integration/test_gold_review_fixes.py -q
& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest tests/integration/test_gold_review_fixes.py tests/integration/test_gold_data.py tests/collector/test_gold_funds.py -q --tb=short
& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest tests/integration/test_gold_review_fixes.py -k 'catalogue' -q --tb=short
```

纠正 fixture 后的缓存 RED，独立 Python stdin 进程中的完整代码：

```python
import subprocess, pytest
from pam.market import gold_collectors as current
source = subprocess.check_output(['git','show','ca574e95d5dba48caa8f96ffdfcf5d6c98cdbe30:backend/pam/market/gold_collectors.py'])
before = {'__name__':'pam.market.gold_collectors_review_baseline','__package__':'pam.market'}
exec(compile(source,'ca574e95:gold_collectors.py','exec'),before)
current._Run.get = before['_Run'].get
current._run_benchmarks = before['_run_benchmarks']
raise SystemExit(pytest.main(['tests/integration/test_gold_review_fixes.py','-k','failed_200','-q','--tb=short']))
```

前端 cwd 为 `D:/PAMDIV/frontend`：

```powershell
& 'C:/Users/xqc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe' node_modules/vitest/vitest.mjs run src/features/gold/pool.spec.ts
& 'C:/Users/xqc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe' node_modules/vue-tsc/bin/vue-tsc.js --noEmit
& 'C:/Users/xqc/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe' node_modules/vite/bin/vite.js build
```

## 交接 / 仍未完成

源码本轮实现与限定测试完成，**独立精确 fix 复审仍待 Root**，不能将本报告当批准。最终 source/decoder/UI 必须绑定本次新提交及其精确 tree，旧 decoder smoke 不可作为新候选证明。

Task4 operational package 已另外报告，ops review O1/O2 仍需本 agent 下一轮本地修复和 Root 限定复审。所有真实 stage、原生七角色、0036/3defs/scope 准入、typed 初采、实际 Owner wire、本地 Node 对实际 wire 解码、外部可信 TLS、自然估值/自然采集/同月完整备份仍是 PENDING；由 Root 冻结新鲜基线、时间、hash、独立审核并执行。本轮未复用旧恢复凭证去清除 STOP，也没有任何 Gold 实际主机动作。
