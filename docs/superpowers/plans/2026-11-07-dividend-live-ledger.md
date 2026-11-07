# Execution ledger — 2026-11-07-dividend-live-alignment

Base d6bdd955c2c827ce2322adde848dbbbbb1081fa1；现 main UI 与 guard 180 秒已合入，工作树清洁。

Pre-flight: Task1 publish_revision 为 Task2/3/5 共用接口；Task3 v2 API 为 Task4 消费接口，字段按 spec 一致。
Ruling: 按 Owner 已授权修复和最新两种模式决定直接执行，不重复请求同项设计批准；按用户要求仅定向回归，不跑全量。
Ruling: 配置保留已识别身份清单，移除运行数据对 dated snapshot 的依赖；没有网络成功的字段明确 pending，不能将配置名称当实时已核验资料。

Tasks 1–4 implementation complete；Task5备份接入 complete，最终集中回归/运行打包中，未部署。

官方源研究：12次有界匿名诊断后停止；H00922真实历史成功。24条映射中18条具备显式官方人民币全收益身份，6条保持待核验，不推测替换代码。报告原文009051/012643/021099确认95%价格指数+5%现金混合口径，不用作统一全收益。

定向RED→GREEN：名称变化、健康lane标签、运行身份不读dated snapshot、DB空时无静态费率/净值回退、原文修订去重、NAV失败留痕/同槽不重抓、双基准Decimal40位、同轮季度/年度、费率未知不冒充采集故障、19项前端切换筛选/分页/排序/刷新与安全原文显示。

独立整体审查在 D:/Asset Manage/pam-dividend-live-repair-20261107/review.md，5项均接受并集中修复：业务截止与审计收尾分离、迟到基准失败留痕、最新概要失败不展示旧数值为当前、健康按最新合格投影、两个旧official-nav重叠来源精确读取。对应 review_boundaries 5项及lane_health2项通过；无次要问题延期。

Ruling: 合法未披露/暂未测算费率为PENDING而非运行故障；保留原文与未知修订，不填0。最新实际失败则隐藏当前数值并保留最后合格历史。
Ruling: 6条基准身份/币种/公开历史缺口不阻塞共同H00922模式；按各自指数模式相应行保持待核验，不能称全24来源实采成功。

最终集中验证：147/147后端定向、19/19前端定向、typecheck/build通过；无全量重跑，无个人金额输出/个人数据变更/主机变更/新crypto。原生产默认DB路径makemigrations警告如实记录，schema无漂移以隔离DB迁移/恢复验证为准。后续原生包/现场切换另有精确清单与独审，不混用本地PASS与现场PASS。
