# 日采与费用接入验证

本次在 `feature/dca-channel-fee-20261106` 独立开发，初始基于 `5af3c0b`，随后集成 `origin/main` 的 `52af69a847a12e88ef15deeffe02e0f2a1d90164`。未改生产服务、配置、数据库或定时器；本文件不证明生产日采已经启用。

## 数据范围

已核对当前系统58个人民币份额、26个父目录，保留86份PDF及原始目录。57个综合费率可展示，021707因官方注明暂无测算而保持未知。52个申购标准可计算；012752、014978、016533、019737、021838、023422未明确普通个人申购标准，保持未知。完整原文与字段来源见同目录README及receipt。

包资源SHA-256：`b61acc25d95827dfb3bd83761763ce0bdd912f28ccbec5d187a07e432ea8866f`。最初4条已核对完整payload保留，不重写其捕获时间。

## 定时行为与启用条件

新增 `fund-product-summary-refresh` 作业，上海时区每天10:00、自然日执行。每个代码每天最多一次持久尝试，同主机串行间隔5.1秒，回调最多两小时；新文档下载，已验证原件复用。解析失败保留原件及最后成功资料，坏HTML/PDF不会永久堵塞次日重取。目录披露日期倒退拒绝发布，读取也不让旧目录覆盖较新资料。

生产启用需要在最新发布中同时迁移 `accounts.0014_dca_purchase_terms` 和 `market.0030_fund_product_summaries`，更新web、scheduler和备份/恢复使用的相应runtime。在已验证的固定私有配置根目录放置 `fund-product-summaries-v1.json`，内容严格匹配 `fund_product_summary_scope.expected_manifest()`；POSIX须为批准用户所有、0600、普通文件，最多16KiB，禁止符号链接。正式profile loader会在每个新进程验证并加载；已加载文件删除或字节改变会拒绝继续运行。

暂停既有scheduler、无活跃租约且通过当前发布检查后，使用正式 `manage.py prepare_fund_product_summaries --scope-manifest <fixed-private-config-file>` 准备setting和job，默认锚定下一个上海10:00。该命令不联网、不立即采集，不改旧source-activation封签。重新加载各角色并验证真实job/API/原件/备份后，才能宣称已启用。新源启用时，旧销售平台费用日采转为跳过，原历史保留。

当前已发布的业务角色为 `cdec0fbd...`、维护角色为 `22d27daf...`，尚不包含本次日采scope。不能仅追加模块路径或先写入第七个job：业务启动器会提前缓存旧 `trial_profile`，旧EID delegate还会拒绝第七个handler（`EID_HANDLER_SCOPE`）。版本库新增 `fund_product_summary_entry` 显式forward适配：新角色验证overlay后、消费者捕获loader别名前调用 `install_profile_loader()`；加载已核对EID delegate后、原outer builder捕获它前调用 `install_eid_build_adapter(delegate)`。不得重写旧封签文件，也不得临时过滤全局handler集合。新hook已通过原delegate与outer调用顺序的隔离测试；实际生产角色的manifest打包、安装与运行验证仍未执行。

## 已核验的边界

- 完整历史收费payload进入不可变DCA修订，旧未知不补零；折扣、申购金额含费、固定收费与金额边界独立计算。
- 真实SQLite浏览器保存验证了旧未知→直销0.35元→其他渠道1折；100元对应0.12元费用、99.88元净金额，保存后官方原件哈希和完整口径可读回。
- 同一PDF次日自动复核后，既有签名预览仍可确认；该回归在旧逻辑返回400，修复后返回201。
- 按用户明确指定的估算口径，允许使用计划中所选最新概要的收费标准计算更早申请，不因披露日晚于申请日而设为未知。收费标准仍冻结在计划修订中，已保存的历史核验记录不改写；资料本身没有明确申购标准时仍不猜零费。
- 原件经生产有界PDF子进程解析；真实PDF进入四张不可变表，完整备份投影可导入新原生SQLite，外键闭合且原生不可变触发器拒绝更新。
- 系统监控保留来源、披露/抓取/检查日期和未知字段原因；份额明细默认收起，仅列非健康项。普通基金费用参考只显示综合年费，日期与费用分项不在普通页面展开。

## 已知基线限制

本次父任务重新验证：相关后端118项通过；新增采集/日作业/独立进程scope验证33项通过、1项因Windows无符号链接创建权限跳过；相关前端206项通过，完整前端550项通过、3项既有失败；真实SQLite收费保存Playwright 1项通过。迁移遗漏检查和diff检查通过。独立审查的5项P2均修复，首次健康请求漏源也已补回归。

集成主分支后，未部署的summary迁移顺延为0030、依赖已部署0029；迁移图唯一末端且旧0029文件不改。相关后端140项通过、1项Windows权限跳过；备份前缀及真实恢复12项通过；主分支intraday回归34项通过；完整前端552项通过、仍仅上述3项基线失败；真实收费保存浏览器测试再次通过。构建、类型检查、lint再次通过。本次新增EID原件、提取文本共198个文件已核对Git暂存字节与本地原件完全一致，禁止换行转换破坏原件hash。上游原始HTML fixture存在原有尾空白，feature相对最新main的diff检查通过，不修改原文。

独立 `5af3c0b` 工作区已复现3项前端auto-refresh单元失败、2项旧应用Playwright失败，以及 `test_trial_all_sources.py::test_all_confirmed_profile_loads_exact_amendment_without_replaying_admission` 的 `Exact Owner confirmed-source decision differs.`。这些失败不能记为本次新增回归，也不能用本次局部通过推断整库全部通过。

## 2026-11-06 实际发布结果

用户随后明确授权部署与每天10:00采集。最终以 `a898a4ba91e171a24dca3bc9091df316a255cc27` 源码和 `13b05e387677ece74b8facd22a552f470d2bd1a04f824b08c7b5c8c38d891776` 运行包完成前向发布；上文“尚未部署”描述属于发布前记录。正式管理命令使用经过manifest验证的Command实例，维护/备份入口先缓存并验证BASE profile再加载新scope。初始准备及维护入口失败均保留STOP与回执，经受控恢复后完成，详情见 `deployment-compatibility.md` 与 `deployment-receipt.json`。

线上3个核心服务、5个定时器active，STOP不存在；7个角色同步更新，原6个作业静态配置不变，新增日采已enabled，首次为北京时间2026-11-07 10:00。未来任务的next_slot尚为空，正式start_at为2026-11-07T02:00:00Z。65个真实Owner GET、外部HTTPS页面与资源哈希通过；新调度generation 68持续心跳，发布后估值作业SUCCEEDED。58份额资料、57个可展示综合费率，源状态按真实缺项保留PARTIAL；每天采集尚未到首个执行时间，不能把配置验证表述为已执行日采。既有备份失败状态保留，本次未重跑加密/备份。Windows保持开机。
