# Task 1 实施报告

状态：DONE_WITH_CONCERNS（Task1 域层实现、定向验证与自审完成；后续任务接入/生产验收未执行）。未执行服务器/生产采集、部署、账户读取或个人事实写入。

## 实际变更

- `gold_catalog.py` 与 `data/gold-otc-scope-v1.json`：18 父基金、43 候选 CNY 代码，固定语义 SHA256，三分组，精确 A/C/D/E/F/I/BASE 身份。目录不包含 NAV、收益或费率研究快照。
- `gold_nav.py`：精确官方详情解析，跳过空栏目，检查代码/分类/父身份/美元标签、正净值/日期/同日冲突。160719 使用无分类 BASE；000307 直接返回原 `NAV_CONTRACTS['000307']` 对象；新增代码恰为 42。
- `GoldEIDRequest` 支持 detail、report、summary、nav、document；EIDHTTP 在发送时重新验证其类型与参数。report 是已证实详情目录的业务别名，HTTP 与 detail 相同、请求 key 分开，允许复用同 slot 原文；不猜测报告 JSON 分类接口。
- `gold_scope.py`：可选封签协议、配置绑定/重检、live/SQLite setting 验证与预算。旧 runtime 未加载/安装 scope 时保持关闭。本任务不接入 loader 或注册 job。
- `GoldFundDataRevision` / `0036_gold_fund_data_revisions`：PROFILE/FEE/RETURN/BENCHMARK，不可变模型与 SQLite 四个不可变触发器，唯一 payload_hash，FundReturnEvidence 外键；不改 accounts。
- `gold_store.py`：严格身份/来源/日期/Decimal 业务载荷、去重出版、原文 replay、ORM-only `pool()`；相同发布日期的冲突不挑选更好收益，较新明确更正可前向替代。
- `gold_returns.py`：复用同报告六列校验与 `include_benchmark=True`，仅完整季度/年度，不接收摘要、提示性公告或不完整自然期间。报告①−③与 Au99.99 收益独立；保留历史配方、版本与变更文字，不能拿当前概要覆盖旧报告。
- `gold_collectors.py`：同 slot claim 去重、持久终态、失败原文保留、公平父基金推进、普通 900 秒/重 3000 秒并截于 22:50。NAV 沿用 Observation/RawMarketEvidence/保护与同日冲突语义；费用/报告重用不可变 PDF，未变费用 PDF 跨月不重新解析。
- 通用代码仅最小前向扩展：NAV parser 分派、EID typed request 白名单、原文 source_kind、共享 attempt 账本重窗口映射、概要精确 scope 参数与 models 导出。原解析器默认参数/载荷不改。

## 严格币种准入与初采顺序

控制器明确要求：封签候选目录与“不含美元”不足以准入 NAV。新增 `PROFILE` key=`share:<code>`，payload `profile_type=SHARE_IDENTITY`，保存精确 code/parent_code/share_class/CNY、source_type、publication_date 与概要 catalog_row 或 report_period，证据 FK 指向运行库已归档原文。

概要必须明确交易币种人民币、代码、类别；嘉实 BASE 与诺安合并 A/C 使用独立真实模板校验。同代码但标题类别错误会拒绝。报告身份仅接受明确的人民币代码/类别关系；国内报告需明确人民币单位。新的未知模板保持待核验。

`run_fees()` 先保存已通过的概要身份，再解析费用；费用段失败不会回滚已经成立的身份。`run_returns()` 可保存精确完整报告的身份。`run_nav()` 在缺乏上述运行库证据时不发布新增 Observation，累计 `identity_pending` 并保留失败终态；已经存在的 000307 来源完全复用。

初采应先取得概要/报告身份，再由后续 NAV 轮次补齐；研究原文只作为测试夹具，没有被本实现导入运行库。池返回 `identity_status/reason/source`，区分候选、已取得详情与币种核验状态。

## 可直接调用的接口

```python
gold_catalog.catalog() -> dict
gold_nav.new_codes() -> tuple[str, ...]  # 42，排除 000307
gold_nav.resolve_contract(code) -> NAVContract
gold_nav.exact_navs(parent, body: bytes, *, observed_on: date) -> dict[str, NAV]
gold_nav.parse_nav(contract, body, *, observed_on) -> ParsedNAV
GoldEIDRequest(kind, code, start=None, end=None, offset=0)

gold_scope.expected_manifest() -> dict
gold_scope.install_scope(value)
gold_scope.load_from_config(config_root)
gold_scope.recheck_config()
gold_scope.enabled(profile=None) -> bool
gold_scope.require_live_setting()
gold_scope.require_setting(database)

gold_store.pool(kind: str, *, at=None) -> dict  # kind 仅 quarter|annual
gold_store.publish_revision(kind, key, payload, evidence, *, observed_at, write_guard=lambda: None)
gold_store.latest_revision(kind, key, at)
gold_store.currency_verified(code, *, at) -> bool
gold_store.identity_from_summary(code, text, *, row) -> dict
gold_store.identity_from_report(payload, text) -> dict | None
gold_store.replay_revision(row, read_body, *, texts=None) -> dict

gold_collectors.run_nav(*, slot, store, owners, guard, write_guard, transport=None) -> dict
gold_collectors.run_fees(*, slot, store, guard, write_guard, transport=None) -> dict
gold_collectors.run_returns(*, slot, store, guard, write_guard, transport=None) -> dict
gold_collectors.summary_identities(text) -> list[tuple[str, str]]
gold_collectors.parse_fee(code, text, *, row, body_sha256) -> dict
gold_returns.parse_report(parent, period, text, *, publication_date) -> list[dict]
gold_returns.history_url(start: date, end: date) -> str
gold_returns.parse_history_endpoint(body, *, target, before=False, captured_at) -> dict
```

`transport` 为现有 EID `.get(request, *, guard)` 协议；测试使用本地 response double，无真实网络。共同基准沿用现有 `fund_return_collection.public_fetch(url, guard)`，仅固定 `https://www.sge.com.cn/sjzx/quotation_daily_new?start_date=...&end_date=...`，没有任意 URL、代理或替代行情入口。EID transport 注入不会替换 SGE fetch；离线测试显式替换该边界。现有 public_fetch 接入 collection_context 时沿用共享 host admission、DNS/匿名/无重定向、30 秒上限与剩余窗口收紧。

每期最多首末两个范围，至多季度/年度共四个 SGE wire 请求；首端严格早于期初，末端不晚于期末，各最多向前 14 自然日；首个失败立即停止该源并以终态 `retry_at` 保存至少一小时退避。BENCHMARK payload 的 `base_evidence_id` 是额外闭包引用，`evidence` FK 是末端证据；Task3 备份接入须包含并校验两端。`replay_revision()` 已提供原文重算/比对能力。

collector 返回 `attempted/accepted/published/failed/cached/unchanged/identity_pending` 计数；accepted 计 NAV 行，published 计费用/报告业务行。每轮 EID wire 预算 133；共同基准另受四次上限。费用使用每父每天一次机会，覆盖其所有份额，日内失败不会因五个时隙重复重抓；NAV **没有父日锁**，同 slot 不重复、18–22 跨 slot 继续监测，内容未变不新增业务快照。

## Task2 JSON 合同

样例：`D:/PAMDIV/backend/tests/fixtures/gold-fund-pool-v1.json`。它由隔离测试数据库调用真实 `pool('quarter', at=...)` 生成，含全部 43 行、已取得详情/身份/NAV/费用/报告与独立共同列。样例 Au99.99 750/825 是明确的纯测试端点，不是实际行情。

顶层：`schema_version: str`, `groups: [{key,name}]`, `periods: {quarter: period|null, annual: period|null}`, `selected_kind`, `rows`。period 包含 `period/kind/start/end/base`。

每行：`code/name/manager/parent_code/share_class/currency/group`、`profile_status/profile_source`、`identity_status/identity_source/identity_reason`、`nav/nav_reason`、`fees/fee_reason`、`comparison`。所有数值为十进制字符串或 null，日期为 ISO 字符串或 null；源码和样例均未使用 JSON number 承载收益/NAV/费率。

comparison：`period/publication_date/nav_return_pct/unit`，`report` 与 `common` 为独立对象，均有 `status/deviation_pp/benchmark_return_pct/benchmark_name/reason/source`；report 另有版本/变更标识/变更原文，common 另有 endpoints。来源对象包含 url/captured_at/observed_at/revision_id/body_sha256。NAV 使用 observation_id。

## 验证证据与命令

固定 Python：`D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe`，全部使用 `-X utf8`，cwd=`D:/PAMDIV/backend`。未运行全量测试。

RED 初始命令：
```powershell
& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest tests/collector/test_gold_funds.py tests/integration/test_gold_data.py -q
```
结果：13 failed，全部因为缺少黄金领域模块/接口；日志 `task-1-red.log`，测试数据库环境正常。

后续真实输入 RED：`-m pytest tests/collector/test_gold_funds.py -q`，发现实际报告基准字段/整期日期缺功能；`task-1-red-real.log`。同批 PDF 费率测试有两项预期误写（0.26、1.28），后按实际原文修正为 0.20、1.24，这两项不作为产品 RED 证据。

追加 RED 命令均同一固定 Python 前缀：
- `-m pytest tests/integration/test_gold_data.py -q`：失败终态缺项原因不准确，`task-1-red-terminal.log`。
- `-m pytest tests/collector/test_gold_funds.py -k actual_full_reports -q`：实际基准字段污染/变更原文缺失，`task-1-red-benchmark-metadata.log`。
- `-m pytest tests/collector/test_gold_funds.py -k 'real_base_and_combined' tests/integration/test_gold_data.py -k 'real_base_and_combined or archived_explicit_cny' -q`：3 failed，BASE/合并概要缺少支持、无显式币种仍发布 NAV，`task-1-red-admission.log`。
- `-m pytest tests/integration/test_gold_data.py -k original_replay -q`：原文 replay 缺少接口，`task-1-red-replay.log`。
- `-m pytest tests/integration/test_gold_data.py -k fee_collector_real_pdf -q`：跨月未变 PDF 仍重解析，`task-1-red-unchanged-pdf.log`；已排除超出既有试运行结束日的错误日期，最终 RED 为真正行为失败。
- `-m pytest tests/collector/test_gold_funds.py -k wrong_named_class -q`：同代码/错类别未拒绝，`task-1-red-exact-class.log`。
- `-m pytest tests/collector/test_gold_funds.py -k rejects_summary -q`：摘要被当完整报告接受，`task-1-red-report-kind.log`。

最终有限 GREEN 命令：
```powershell
& 'D:/Asset Manage/PAM-wu040-limited-linux-runtime-20261028/backend/.venv-overall/Scripts/python.exe' -X utf8 -m pytest tests/collector/test_gold_funds.py tests/integration/test_gold_data.py tests/collector/test_fund_nav.py tests/collector/test_dividend_live_collection.py tests/unit/test_dividend_fee_parser.py tests/unit/test_fund_return_parsers.py tests/integration/test_dividend_fee_collection.py tests/integration/test_dividend_return_collection.py tests/integration/test_fund_return_store.py tests/integration/test_product_summary_scope_loading.py -q
```
结果：121 passed、1 skipped、0 failed，61.53 秒。唯一 skip 为 Windows 不支持当前测试所需临时 symlink（`test_product_summary_scope_loading.py:65`）。日志 `task-1-focused-final.log`。其中黄金新增测试 37 项，其余为直接受影响有限回归。

真实输入覆盖：18 父详情/43 候选份额逐一离线 exact_navs 校验全部通过，见 `task-1-offline-identities.log`；国内 000307 2026Q3、QDII 161116 2026Q3/2025Y 六个人民币行均 AVAILABLE；真实 1554168 PDF 通过原隔离 worker，管理费 1%、托管费 0.20%、官方综合测算 1.24%；1609164 PDF 经原报告 worker 实际采集路径测试通过。保留美元 1554154 与 BASE/合并概要原文。

原文夹具增加专属 `.gitattributes`，HTML/TXT/PDF 为 `-text -diff`，避免 Windows Git CRLF 自动转换破坏原字节。提交前逐一读取暂存 blob 并与 provenance.json 比对，14 个原文 SHA256 全部一致；未修剪来源自身的空白。

迁移：最初裸 `manage.py makemigrations --check --dry-run` 因默认本地 DB 路径不存在产生 RuntimeWarning，不能作为完整迁移证据。随后在已迁移的 env 隔离库执行 market dry-run，`task-1-sample-migration.log` 为无警告 `No changes detected in app 'market'`、1 passed；最终测试 `test_market_migration_state_matches_models_on_valid_isolated_database` 再次验证无漂移、表存在且四触发器齐备。`git diff --check` 无空白错误。

## 自审、限制与后续接入

- 已自审共享 diff：所有旧 scope/解析默认逻辑保持，未改旧不可变载荷、旧 migration、jobs、backup、frontend 或 API 路由。
- SQLite JSON scalar 会把无前导零代码 `"161116"` 解成 int；缓存身份集合改读整个 JSON 对象，保留精确字符串，跨月测试已覆盖。
- Task3 仍须将封签 scope 接到实际 loader/setting/job、全局资源、五轮 NAV、交易日与报告披露规则、费用月度 version_signal/fair progress、备份闭包。不能以本任务离线测试代替这些接入或自然调度验收。
- `run_fees()` 当前月成功后跳过。Task3 接“本月发现新版本”信号时，应增加已审 `changed_parents` 等输入或读取其持久版本进度，使已成功父重新进入，同时保持每日机会不重置。此策略集成尚未在 Task1 接入；未声称完整月度调度已验收。
- 新模板若不能明确 code/class/CNY 或完整报告期，会保持待核验；需要新真实原文与定向 parser 修订，不能模糊名称补值。
- 本机实际 SGE 旧历史入口 403 的已有研究记录保留；本任务只离线模拟成功/失败分支，不请求任何 SGE/EID 网络、不绕过拒绝、不导入 web 摘要。真实共同基准当前可得性仍需受审实采验证。
- JSON 费用保留官方综合测算、明确组成和法律费率条款；未把未审复杂档位转成可执行交易费率，未按类别造零。
- 本报告与测试均不代表发布、生产初采、自然轮次、整体项目/Gate/WU 验收完成。

实现提交：`90c79c5a4e6c48f2e6a9c2ea5fb72aaf7e9a5e4c`（`feat(market): add source-bound gold OTC fund domain and collectors`）。报告独立提交，不改实现。
