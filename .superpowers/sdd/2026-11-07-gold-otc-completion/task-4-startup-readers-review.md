# Task 4 独立 startup reader / factory 修复审查

日期：2026-11-08。范围：release_builder.py、prepare_sources.py 的两个独立 reader 变换、实际生成文件及命名冷读取验证。未读取 publication/recovery，未审查或批准恢复控制计划。

## 判定

- **Reader 缺失 Gold 资源绑定：ADDRESSED。**
- **限定规格与质量：PASS。** 本轮无 Critical、Important 或 Minor。
- **实际恢复/部署：NOT_REVIEWED / NOT_APPROVED。** 本报告不是 STOP 解除、恢复服务、初采或备份执行批准。后续精确恢复包仍须独立审查实际已准入基线及写集。

## 根因证据与最小修复

已读取 STARTUP-RECOVERY-BRIEF.md 与实际 standalone-gold-resource-diagnostic.json：在真实独立 observer 前缀之后，resource_root=null，Gold scope 读取落入旧 BASE/backend/pam/market/data/gold-otc-scope-v1.json 并 FileNotFoundError。诊断未执行guard callback、0写入/0来源HTTP，不能被解释为guard通过；但它直接支持独立 reader 未绑定新增资源的根因。

`release_builder.py:96`–`:119` 新增 transform_gold_reader，只接受 observer_runtime.py / backup_runtime.py：

- 保留原入口最先执行的 runtime.verify(manifest SHA) 与原 BASE validate_code_seal(version=2)。
- 在原 package overlay 已建立之后、任何 wrapped profile消费者之前，先以 here/market/data 安装 Gold resources；目录及catalog内容由原 gold_runtime/gold_catalog 验证。
- 用实际 effective_from 重新计算 expected_manifest并严格相等。
- 以 mode=ro、query_only=ON、2秒timeout打开既有数据库，调用原 load_scope，检查实际 config与manifest一致、真实setting version/value一致。
- observer插入点位于 install_profile_loader前；backup插入点位于 fund_return_scope前，也早于其 profile wrapper和prior bridge/manage回调。

没有创建scope/setting，没有导入或调用Django setup，没有新增来源请求、采集callback、backup/crypto入口，也没有更改原validator或STOP语义。backup原有bridge/manage行为保留，**本次审查没有授权执行这些回调**。

变换使用唯一锚点替换并compile；继承其余原始reader源码，只统一换行。实际已验证新两个reader分别精确等于该变换作用于sealed V17原字节，未从当前checkout臆造完整启动器。

## 工厂声明与真实候选

`prepare_sources.py:64`–`:65` 对两个reader执行上述变换，之后和全部源码一起编译并封入manifest。候选metadata在81行明确声明：

```json
{"launcher_changes":["runtime.py","observer_runtime.py","backup_runtime.py"]}
```

产品changed_files仍表示41个backend产品delta；launcher_changes另行表达工厂生成的入口变化，不能仅凭产品delta清单忽略reader差异。后续新的精确恢复控制必须显式核对并接纳这些launcher字节；原stage白名单不能被推定自动兼容。本轮不审尚在实现的恢复控制。

实际本地候选：`publication/source-ebb9b3b-r4`

- source：ebb9b3b8c6b0e2827a2c84b2b29f1c91dee49dbc
- manifest SHA256：90a02fe7f26c5e5d97e67b7b5325b5692b2a245f5ce72cf148cf73a18339bfbc
- 相对已stage 2e5/r3：只有 observer_runtime.py、backup_runtime.py 两文件变化；其余255文件（含runtime.py）逐字相等。
- Goldscope完整dict和effective_from（2026-11-08T02:38:54.429607Z）完全相等，没有重新准入或挪动既有scope边界。
- 全257文件实际size/SHA与新manifest闭合；reader-forward-comparison.json描述与独立计算结果一致。
- 候选仅本地，未因此升级为已stage/已恢复/已采集。

## 冷读取与无副作用验证

已阅读 startup-readers-red.log / green.log：修复前8 failed，修复后8 passed in 2.39s。两reader分别覆盖valid、missing-config、bad-setting、bad-manifest；负例要求对应明确错误，不将任意异常视为PASS。

测试刻意以旧BASE缺少Gold data构造真实资源缺口，执行实际reader前缀和真实Gold catalog/scope/config/SQLite逻辑，不通过native_common.gold_binding预装Gold。平台runtime.verify/原RC读取是fixture seam，不把它冒称实际Linux seal/UID或完整guard证明。测试在新增Gold块后停止，不调用monitor/guard/backup业务回调。

本轮针对“新增reader是否仍保持纯读取且不导入Django”这一剩余疑点，额外仅运行两个实际生成reader的valid冷前缀：

- 所有SQLite打开强制物理mode=ro；
- 审计hook拒绝网络/socket、subprocess/os.system及文件写入；
- 完成Gold绑定后显式断言sys.modules无django及django.*；
- 两个reader均通过，0来源HTTP、0crypto、0主机操作。

```json
{"probe":"REAL_GENERATED_READER_READONLY_COLD_PREFIX","reader":"observer_runtime.py","passed":true,"no_django":true,"source_http":0,"crypto":false,"host_operations":0}
{"probe":"REAL_GENERATED_READER_READONLY_COLD_PREFIX","reader":"backup_runtime.py","passed":true,"no_django":true,"source_http":0,"crypto":false,"host_operations":0}
```

本地隔离fixture保留于 C:/Users/xqc/AppData/Local/Temp/gold-reader-review-j31yau5n。未重复运行已报告8项或旧14/58等套件；未修改实现代码、已stage工件或失败证据。

## 本轮工厂身份及剩余边界

- release_builder.py SHA256：e8cf337be55a244c95fa8097d15fa9190b1b904e9a9077ebf58e2d4a4addf070
- prepare_sources.py SHA256：89ee541e140fa3300f34e8a42013f7847c83277d5f0dd70476c0cd97d314bf7c
- test_startup_readers.py SHA256：8f71323a0a6c5a9f9088123dec5786df94464f39ddd655880353c8facf4eda8c

这两个factory身份已不同于旧607批准记录中的工厂seal；后续新恢复审查必须使用新值，不复用旧factory批准。

实际主机仍须在精确恢复方案中验证**无Gold预装的真正独立observer guard/check-only及backup reader前缀**，并保留原RC、manifest、Gold config/setting、已存在0036/16defs15enabled、旧cursors/机会、STOP及失败记录。不得重做admission、重放旧controller，或用本地reader PASS代替完整原生启动/资源测量/网页可用性证据。自然采集、来源覆盖、API/TLS和备份状态继续独立判定。
