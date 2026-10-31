# EID已确认份额净值采集修复

Owner要求核对申购状态是否为快照、说明股票数据实际可采集程度，并修复已配置份额采集失败。范围为既有26个人民币NAV（含基金池23个）、23母基金/79份额检查，不扩56个未配置NAV或新增来源。

证据：2026-10-31 17:17只读运行记录，SOURCE01为6复核/20失败，EID received0；SOURCE02/04亦received0，继续沿用归档事实。17:32服务器DNS全公网，独立默认TLS握手报TLSV1_ALERT_INTERNAL_ERROR（0 HTTP请求）。当前默认EIDHTTP选择https，而既有封存资料与2026-10-30设计允许该站已确认公共HTTP路径。

- [ ] 写失败测试：默认confirmed collector应使用既有EID专用HTTP；通用EIDHTTP默认HTTPS、主机/路径/代码/日期/间隔/退避/无凭据/重定向拒绝保持。
- [ ] 最小修复默认接线；添加独立受manifest约束的运行扩展，显式装配同一fund collector/client，复用现有SOURCE05修复provider，其余合同/估值handler保持，不修改封存base或数据库schema/作业/游标。
- [ ] 相关定向单元/集成验证和代码独审，不重跑全量。
- [ ] 精确stage/验证/单scheduler受控切换及观察器/备份校验pins前移经独立审查；保持web/Caddy/预算/原S/E，busy作业不截断。不旁路自然槽预算或重复启用作业。
- [ ] 复核后续自然槽真实请求/原文/精确身份校验/入库，失败如实保留；更新实际覆盖矩阵和仓库状态。SOURCE04新公告自动解析不预签成功；formal40/44/WU042pending/Gates保持。
