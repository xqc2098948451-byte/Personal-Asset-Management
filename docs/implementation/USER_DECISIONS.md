# User Decision Points

Plan: `IMPLEMENTATION_PLAN_V1`

Status: `READY_FOR_REVIEW`

Authority: `PRODUCT_BASELINE_V1` / `FRONTEND_BASELINE_V1` / `ARCHITECTURE_BASELINE_V1`

本文件仅为规划；所有WU尚未开始、未获执行授权，所有兼容/source/deployment检查当前NOT RUN，服务器NOT AUTHORIZED。

已确认PREF-001原生Python/Node与未来Linux、PREF-002单owner本地密码，无需重复询问。当前仅标记相关决策，不要求用户现在全部作答；普通框架/版本/文件组织由技术验证承担。

| ID | 当前状态 | 需要的决定 / 用户影响 | 询问时机 | 未满足时 |
| --- | --- | --- | --- | --- |
| UDR-001 | USER_DECISION_REQUIRED | local-production-like HTTPS：当前用户/独立测试profile的受限CA信任，或已有可信TLS方案；不自动导入系统全局CA | WU-040即将开始TLS/local真实场景前；WU-001只binary/loopback HTTP烟雾无需先问trust | 仅loopback HTTP debug，不宣称HTTPS/Gate2安全场景PASS；拒绝trust时需review可验证替代 |
| UDR-002 | USER_DECISION_REQUIRED | 独立备份介质/容量、密钥保管人与恢复操作、候选daily7/weekly4/monthly12、RPO≤24h/RTO≤4h；真实演练后才承诺 | WU-039即将实施介质/加密/restore前，不能等Gate5才发现无key | 可继续规划；不得采购/连接介质/云或承诺目标，不把同盘备份当独立抗磁盘故障 |
| UDR-003 | USER_DECISION_REQUIRED | 未来Linux主机/provider、public/private入口、域名/网络/证书/费用和范围 | WU-044执行授权准备前，且Gate1–8已有效；不得因此提前访问server | 无server access/购买/DNS/服务部署；server NOT AUTHORIZED |
| COND-001 | CONDITIONAL / NOT TRIGGERED | 仅关键公开数据确需付费时的费用、许可、外部依赖和范围 | 相关SOURCE checkpoint证实可靠匿名官方方案不足且提出可review方案后 | 不默默订阅、不绕认证/反爬；先GPT评估，产品能力BCR、技术源ACR/review |

策略目标/tolerance/freshness/goals、实际基金/债券/现金资料是未来系统中的用户配置/人工事实；在相关WU即将执行或真实验收需要时提供，不现在收集，不将缺失值补成业务常量。没有额外账户权限或金融登录决策选项。

## 两个独立用户结论

- Gate8 USER_ACCEPTANCE_PASS：WU-043只准备RC、本地启动程序与checklist，用户本人实际使用后明确作出结论；未回复不是PASS，Codex/GPT/E2E不能代签。
- Gate9 EXPLICIT_SERVER_DEPLOYMENT_AUTHORIZATION：Gate1–8有效之后用户独立批准具体release、host、入口、费用、deploy范围；它与UDR-003基础选择、Gate8使用验收都不同。没有Gate9不得创建WU-044执行授权。

所有决策记录最小必要内容、时间与适用release/config；不能将旧决策自动扩大到新费用/主机/信任范围。本轮只规划，Next action仍Return IMPLEMENTATION_PLAN_V1 to GPT for independent review。
