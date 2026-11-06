# 日采与费用接入验证

本次在 `feature/dca-channel-fee-20261106` 独立开发，基于 `5af3c0b`。未改生产服务、配置、数据库或定时器；本文件不证明生产日采已经启用。

## 数据范围

已核对当前系统58个人民币份额、26个父目录，保留86份PDF及原始目录。57个综合费率可展示，021707因官方注明暂无测算而保持未知。52个申购标准可计算；012752、014978、016533、019737、021838、023422未明确普通个人申购标准，保持未知。完整原文与字段来源见同目录README及receipt。

包资源SHA-256：`b61acc25d95827dfb3bd83761763ce0bdd912f28ccbec5d187a07e432ea8866f`。最初4条已核对完整payload保留，不重写其捕获时间。

## 定时行为与启用条件

新增 `fund-product-summary-refresh` 作业，上海时区每天10:00、自然日执行。每个代码每天最多一次持久尝试，同主机串行间隔5.1秒，回调最多两小时；新文档下载，已验证原件复用。解析失败保留原件及最后成功资料，坏HTML/PDF不会永久堵塞次日重取。目录披露日期倒退拒绝发布，读取也不让旧目录覆盖较新资料。

生产启用需要在最新发布中同时迁移 `accounts.0014_dca_purchase_terms` 和 `market.0029_fund_product_summaries`，更新web、scheduler和备份/恢复使用的相应runtime。在已验证的固定私有配置根目录放置 `fund-product-summaries-v1.json`，内容严格匹配 `fund_product_summary_scope.expected_manifest()`；POSIX须为批准用户所有、0600、普通文件，最多16KiB，禁止符号链接。正式profile loader会在每个新进程验证并加载；已加载文件删除或字节改变会拒绝继续运行。

暂停既有scheduler、无活跃租约且通过当前发布检查后，使用正式 `manage.py prepare_fund_product_summaries --scope-manifest <fixed-private-config-file>` 准备setting和job，默认锚定下一个上海10:00。该命令不联网、不立即采集，不改旧source-activation封签。重新加载各角色并验证真实job/API/原件/备份后，才能宣称已启用。新源启用时，旧销售平台费用日采转为跳过，原历史保留。

## 已核验的边界

- 完整历史收费payload进入不可变DCA修订，旧未知不补零；折扣、申购金额含费、固定收费与金额边界独立计算。
- 真实SQLite浏览器保存验证了旧未知→直销0.35元→其他渠道1折；100元对应0.12元费用、99.88元净金额，保存后官方原件哈希和完整口径可读回。
- 同一PDF次日自动复核后，既有签名预览仍可确认；该回归在旧逻辑返回400，修复后返回201。
- 原件经生产有界PDF子进程解析；真实PDF进入四张不可变表，完整备份投影可导入新原生SQLite，外键闭合且原生不可变触发器拒绝更新。
- 系统监控保留来源、披露/抓取/检查日期和未知字段原因；份额明细默认收起，仅列非健康项。普通基金费用参考只显示综合年费，日期与费用分项不在普通页面展开。

## 已知基线限制

本次父任务重新验证：相关后端118项通过；新增采集/日作业/独立进程scope验证33项通过、1项因Windows无符号链接创建权限跳过；相关前端206项通过，完整前端550项通过、3项既有失败；真实SQLite收费保存Playwright 1项通过。迁移遗漏检查和diff检查通过。独立审查的5项P2均修复，首次健康请求漏源也已补回归。

独立 `5af3c0b` 工作区已复现3项前端auto-refresh单元失败、2项旧应用Playwright失败，以及 `test_trial_all_sources.py::test_all_confirmed_profile_loads_exact_amendment_without_replaying_admission` 的 `Exact Owner confirmed-source decision differs.`。这些失败不能记为本次新增回归，也不能用本次局部通过推断整库全部通过。
