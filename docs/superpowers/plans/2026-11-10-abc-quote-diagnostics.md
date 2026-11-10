# 农行报价诊断测试版实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 为农行报价提供可追踪的更新判断、处理阶段与失败原因，按原自然槽验证后发布测试版。

**Architecture:** 复用隔离worker、原安全校验及发布机制；添加仅SOURCE05使用的16KiB有界诊断进度/终态文件与API投影，不引入数据库迁移或第三方日志服务。

**Tech Stack:** Python/Django/SQLite、既有CDP浏览器、Vue/TypeScript。

**Spec:** `docs/superpowers/specs/2026-11-10-abc-quote-diagnostics-design.md`

## Global Constraints

其它通道不改；无新银行/作业/源端点/额外重试/费用/清理/crypto/延期/关机；不重跑全量。9原槽、同银行与日期身份、严格安全/schema、原历史和良好报价保持。诊断每轮≤16KiB/32阶段，日志缺失/中断不得假成功。

## Review Focus

- 真实有效空列表与页面没加载、schema失败区分。
- 同日价格变化与内容重复区分，查询失败不假判未变化。
- 原报价成功但资料补齐失败不得回退为报价未取得。
- worker被终止仍有最后阶段；不能读取另一轮或伪造/损坏日志。
- 原生runtime实际绑定新捕获器/诊断，旧delegate不掩盖新逻辑。

### Task 1: 诊断协议和落盘

Files: `backend/pam/market/quote_diagnostics.py`、`backend/tests/collector/test_quote_diagnostics.py`。
- [ ] 写反例：无查询证据、同轮状态、hash/银行/日期匹配、超限/损坏/陈旧/重复终态、写路径安全。
- [ ] 运行失败测试；实现封闭状态/原因映射、原子进度、不可变终态、只读读取与摘要。
- [ ] 定向验证通过。

### Task 2: 捕获与发布阶段

Files: `quote_capture.py`、`quote_navigation.py`、`confirmed_bonds.py`、相关collector/integration测试。
- [ ] 写无报价查询证据、各等待阶段超时、响应/schema错误和已发布后补齐失败的反例。
- [ ] 给原捕获器绑定有界进度回调和安全失败细因；空结果按严格原请求/响应校验建显式证据，保留原非空标题/行身份绑定。
- [ ] 在collector中关联run/attempt，分别记录查询/语义比较/校验/发布/补齐；保留实际错误和旧报价。
- [ ] 定向运行，不手工加抓或改额度。

### Task 3: API与前端

Files: `backend/pam/api/bond_market.py`、`collection_lane_health.py`、现有债券行情/监控组件与解码测试。
- [ ] 以测试固定未知/无记录/未变/失败不同展示和旧数据日期。
- [ ] 添加可选诊断字段和简短原因/展开详情；关联当前轮次，不覆盖其它来源原因。
- [ ] 相关组件/类型/构建验证。

### Task 4: 独审、受限现场验证与发布

- [ ] 全分支独立代码评审并修复实质问题。
- [ ] 生成新精确候选/七角色与UI切换清单；先原生只读图证明，按已验证idle边界和normal pager切换，独审实际集成。
- [ ] 只观察一个原合法农行自然槽；不补漏槽或加请求。记录实际是否有报价/新数据/技术失败，不能以诊断通过冒充来源成功。
- [ ] 更新状态/证据/PROJECT_CONTEXT及维护账本，校验索引后普通推送main，释放串行窗口。
