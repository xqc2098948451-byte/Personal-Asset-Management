# 每日参考行情：三项接入，LBMA 待授权

工程接入及限定恢复已完成；三项来源完整验收仍未完成。以下结果来自2026年11月5日实际回执。

Owner 确认标普500、纳斯达克100和国内黄金仅需每日收盘；渠道为 FRED SP500/PRICE、FRED NASDAQ100/PRICE、上金所 Au99.99。国际黄金指定 LBMA Gold Price PM；Owner 没有授权数据访问，因此保留待接入，零请求、零替代值，不使用 CFD、期货或 ETF 代替。

独立只读接口 `/api/v1/market-references/` 与股票/黄金行情卡片不依赖个人持仓估值批次，不影响基金净值、资产金额、策略及风险计算。接口只读取持久化值；页面沿用可见联网时每60秒读取，不触发抓取。真实行情日期、来源、迟延或失败提示保留。

每项每日最多2次请求，重试至少间隔1小时，同主机至少5秒，单响应2MiB/30秒。正常两项指数在北京时间10点后、国内黄金18点后，复用原公开参考回调；19点原槽仅在既有900秒窗口内收尾。初始化是受审的一次三项有限采集，可在正常槽外读取已收盘日期，仍计入同日额度且每项仅允许一次初始化。没有新增常驻作业、timer、费用或试运行延期。

原文及精确规范化结果存于不可变市场快照，沿用现有收益率bundle的内嵌证据方式。备份仅选择每项最新市场快照；机会/结果保留审计哈希，不恢复成可重放任务。市场0026是唯一新增迁移，新setting独立，原设置/作业/月窗保留；旧真实良好备份的迁移前缀兼容包含并发工作日定投 accounts0012。

已完成：来源解析、HTTP/配额/事务、独立API、Vue卡片、调度、监控及市场备份投影的定向验证。独立代码审查发现并修复畸形HTML跨来源中断、FRED单位缺失两项问题，均先复现失败后通过回归。另有小项：卡片暂未显示采集时间，API已保留；页面保留行情业务日期。

原生启动setting缺失校验已修复，实际生成门的缺失/版本错/内容错/正确4例通过；launcher原唯一OnFailure、SIGTERM及child生命周期3例通过。118文件候选图在无DB/HTTP条件下完成原生加载验证，新旧备份迁移元数据兼容通过。

实际source `52fd8ef79003b9cca96c92d5fd889048358b811b`，manifest `1b143b3d9826e28d06c9cc00518b4feff3c7c278465b487aae5b40efba1b7820`，kind `PAMTrialDailyMarketReferencesV11`。运行目录`/home/pamtest/pam-wu040/releases/fund-live-cny-52fd8ef79003b9cca96c92d5fd889048358b811b`，UI目录`/home/pamtest/pam-wu040/releases/ui-market-references-52fd8ef79003b9cca96c92d5fd889048358b811b`。六个原unit仅前移文件封签，Caddy静态根前移；并发工作日定投source375f682的功能及accounts0012保留。

| 行情 | 本次请求 | 实际结果 | 完整来源验收 |
| --- | --- | --- | --- |
| 标普500 FRED | 1 | REFERENCE_NETWORK_FAILED，价格/日期为空 | PENDING |
| 纳斯达克100 FRED | 1 | REFERENCE_NETWORK_FAILED，价格/日期为空 | PENDING |
| 上金所Au99.99 | 1 | 已发布2026-11-05收盘884.09元/克，源涨跌20.30元/2.35% | 初采通过；正常槽待验证 |
| LBMA Gold Price PM | 0 | AWAITING_ACCESS，无替代值 | 待Owner取得授权 |

两项FRED失败只记录到网络失败类别，现有证据不足以断定DNS、TLS、连通性或读超时的具体原因；没有宣称解析失败，也没有新增旁路探测或额度外请求。初始化机会即使失败也已消耗，不重放。下一正常来源槽需取得同run实际尝试、快照与发布证据；估值成功、经过时间、API200或安装成功均不能代替。

第一次controller在迁移/三项初采/前移后，于13:10:03Z因`probe_api.py`把合法`PRAGMA query_only`也拒绝而失败，调用原唯一停止路径。原失败字节收据`deploy.stdout` SHA256 `53f9fc4187eebc2b4b60ba23c24c73c27519709b6525038ad2dd4309290f750e`与原STOP保留。回归先复现后修复，仅放行本连接query_only，不放松SQL写入/DDL/ATTACH限制。

精确恢复plan `c2465bb045644ed3924243e8324e831361f4a4187c8bcc5a9d35515fb70abfd5`经独审后，于2026-11-05T13:25:26.634207Z完成。只读检查当前迁移/三请求三结果一快照后，原STOP原字节以NOREPLACE归档至本次控制目录`STOP-PRESERVED-DEPLOY-R1`，恢复原三业务服务和四timer、唯一scheduler lease60推进；没有重做迁移、初始化、备份或crypto。停服时间计入原月窗。

实际四个Owner应用视图均200并且诊断读取零SQL写；参考行情/健康DTO通过已发布前端严格解码。公网`/equity`、`/gold`、`/alive/`严格TLS通过，index/JS/CSS哈希匹配构建，匿名参考API403。独立monitor采样13:25:53Z实际HEALTHY，database OK、integrity PASSED、lease CURRENT、backup LOCAL_ONLY；DB quick_check=ok/FK0。运行健康不等于所有行情来源成功，SOURCE03仍DEGRADED/PARTIAL、published1/failed2。

有限验证为后端45项、前端80项、类型与生产构建；四个合成浏览器视图覆盖桌面/窄屏及持仓API失败时参考卡片独立展示。实际DTO解码及HTTPS检查不等同真实登录浏览器交互验收。独立代码、精确操作和实际回执集成审查已完成，最终P1/P2=0；均未重新全量测试。

尚待：两项FRED取得真实数据并分别验证正常日频槽；SGE正常日频槽；新结构下一自然daily的完整加密备份证据；真实登录浏览器完整工作流。此次未执行新的backup/encrypt/decrypt/restore/GC，不把既有LOCAL_ONLY或旧良好包计作本次新结构恢复通过。旧weekly驱动封签过期，须原到期/去重/精确独审后才可执行，不因新行情上线补跑。

正式进度保持40/44，WU042 IN_TRIAL_ACCEPTANCE_PENDING；原S/E、独立备份交付及正式Gate5/8/9不由本次行情功能自动完成。不执行全量重测、crypto、清理、关机或生产部署。

私有证据目录：`D:/Asset Manage/pam-daily-market-reference-20261104/`。关键回执：`recovery-result.json`、`host-after.json`、`references-readback-final.json`、`actual-decoders.json`、`public-final.json`及`actual-integration-review.json`；原失败记录不得重放或改写。
