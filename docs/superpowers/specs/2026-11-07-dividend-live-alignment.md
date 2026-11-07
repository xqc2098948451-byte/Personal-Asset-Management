# 红利基金动态数据与双基准比较

Owner 已授权修复 feature/a-share-dividend-research-20261106，并确认同时展示两种比较模式供选择。

## 范围

- 红利产品继续按 24 个跟踪指数及 5 个编制规则组分类。149 个已识别场外人民币份额为准入身份清单；身份清单不是行情或费率快照。
- 不采集红利申购状态、限额及此类公告；交易费率与申购资格不同，仍从官方产品资料概要自动采集。
- 运行 API 只读已入库的官方资料、费率、净值、季度/年度报告和指数数据；没有入库记录时明确待采集，不回退研究快照。
- 净值进入现有 Observation/证据保护体系，持仓仅消费人工实际持有的份额；持仓估值、成本、损益公式不变。
- 元数据、费率和统一基准新增 append-only DividendDataRevision，原文使用现有 FundReturnEvidence/RawBody；更新保留历史与备份可重放性。

## 双基准

- TRACKED_TOTAL_RETURN：按基金所跟踪的指数分别映射人民币全收益指数，基金报告净值增长率减同期间指数全收益；称为跟踪偏差。
- COMMON_TOTAL_RETURN：全部使用中证红利全收益 H00922，基金报告净值增长率减同期间 H00922 全收益；称为相对收益。
- 季度采用完整季度、年度采用完整自然年；基期日及期末日如非交易日取不晚于该日的最近官方值，最多回溯 14 日，并展示实际日期。
- 价格指数不替代全收益指数；美国基金不参与红利基准；未知映射和缺少历史端点均保留 PENDING，不补零或重新分配权重。
- 保留原报告①/③及差额作为原文信息，不能把原报告常含 95% 指数+5%现金的混合基准称为统一全收益基准。

## API 和界面

- dividend-research 保持现有父基金/份额结构；nav 不再携带快照值，fee 可为空；observed_on 为最近资料检查日或 null。新增 operational=true；实际名称只从最新合格资料读取，未采集名称仅作为已配置身份提示标注。
- dividend-returns 查询增加 mode，默认 TRACKED_TOTAL_RETURN；响应 schema_version=dividend-unified-return-v2，benchmark_policy=mode，period/bounds/deviation_unit/rows。
- 行包含 share_code/share_name/parent_code/index_code/index_name/period、nav_return_pct、report_benchmark_return_pct、report_deviation_pp、benchmark_code/name/return_pct/basis、deviation_pp、status/reason、publication_date/source_url/observation_id、benchmark_source_url/benchmark_base_date/benchmark_end_date。
- 两种模式切换，规则组/跟踪指数筛选，同一期间按偏差升降序、未知最后，每页 10 条；展示具体缺口、数据日期和来源。可见联网时使用现有自动 GET 刷新，不触发采集或改写草稿。

## 运行约束

- 不重跑全量测试；针对新链路、健康检查、备份闭包和前端回归验证。
- 基金 18–22 点五轮；复用 EID 全局 host 5.1 秒、退避、固定公开端点和 15 分钟窗口。检查也记入机会；已下载相同不可变 PDF 复用，未变化不重复发布。超时后公平推进，不加即时重试。
- 红利的元数据/NAV 同一个详情响应供两个解析器使用，避免重复网络；费率独立受限任务。报告两个目标期间同一到期轮次，不按单双周遗漏年度或季度。
- 不并发部署，不改变试运行 S/E，不关机，不动个人数据，不自动通过 WU 或生产 Gate。上线前独立审查精确运行清单；没有现场回执不声称已上线。

## 验收

真实原文解析覆盖份额变化、名称变化、CNY 身份、缺失/歧义费率、非交易日端点和价格/TR 混淆；持久化去重、原文重放与健康 API 不因新 lane 失败；前端切换、排序、未知原因、10 条分页和自动刷新通过定向测试。外部来源实际成功与本地测试分开汇报。
