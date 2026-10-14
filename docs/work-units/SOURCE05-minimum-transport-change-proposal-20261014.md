# SOURCE-05 最小 ACR/IPCR 变更提案（原提案及批准记录）

2026-10-14决议更新：[UDR-007](../decisions/UDR-007-source05-minimum-production-transport.md)已明确批准本范围的正式ACR/IPCR形成、独立审查与零实质问题后的发布；Architecture V8/ACR-007和Plan V5/IPCR-004已分别完成。无需重复审批本范围，SOURCE-05仍NOT_PASS、WU-017尚未实施。下文DRAFT/NOT APPROVED等是原提案时点记录及历史review范围，不覆盖新决议；后续状态见[发布后评估](SOURCE05-post-publication-assessment-20261014.md)。

Status: `DRAFT / NOT APPROVED / NO FROZEN CHANGE / NO RUNTIME CHANGE`。基于 main `3e4810797bb64a488e608554496e3c4cd9158f4b` 的 Architecture V7 / Plan V4。仅受影响的 SOURCE-05 production POST 路径暂停；其他已准入 WU 继续。

## 实际冻结边界

ACR-006 明确：“此 ACR 不把现有手工 assessment-only POST 提升为 production transport”，并要求 production transport/evidence 合同另行精确 review。MD-03 目前只允许默认匿名 GET 和 ACR-002/003/004 的手工、六券、hash+closed projection 评估例外。因此现有授权不能直接注册 generic production POST，也不能把 assessment 投影冒充完整原件。用户要求遇到 material frozen boundary 准备最小纠正；本文件是具体可审查提案，未修改冻结正文或 manifest。

## 拟议 ACR：只有报价查询端点

允许未来 SOURCE-05 已准入 adapter 使用匿名 read-query POST：

`https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation`

请求固定 JSON 七字段：`quotationDate` 为明确 requested Shanghai 日期（严格 YYYY-MM-DD，不代表响应行业务日期）；`traderCode="0002"`；`bondFeature=""`、`bondNameAbbr=""`、`remTerm=""`、`sortInfoForFirstTab=""`、`sortInfoForSecondTab=""`。禁止调用者 URL/host/path/header、额外参数、日期范围、其他机构 selector。只读取该日农行相关公开报价候选，依 BOND-002 五类过滤；未确定类别保持 unresolved，不凭名称排除。当前六券只保留验证向量，不作生产永久白名单。

`/cbiw/GetBase/queryBondByCode` 的 generic POST、整市场/批量历史、其他机构、账号/金融 Cookie/Token 均不在本提案。SOURCE-06 可独立使用已审查公开 GET 原件，不新增该 POST 依赖。

保持原 DNS 全公网预检、SSRF、默认 TLS 校验、无 redirect、无 auth、无 Cookie 持久化、禁用 ambient proxy 的安全合同；一次机会最多一次网络尝试，资源上限2 MiB，5秒 host 最小间隔，连接/读取超时沿用 PublicHTTP 已审查值。现有实现预检后由 HTTPX transport 再解析，不能冒称已实现 DNS 地址与连接绑定；未来 production transport 精确安全审查必须核实实际连接仍满足公网目标约束及 DNS 变化边界。429/timeout/TLS/DNS/403 等失败保存结构化结果并降级，不重试风暴。UDR-006 08:00–19:00每小时最多一次、每日最多12次只是未来 scheduler 上限，本提案不启动 scheduler。

## 拟议生产 evidence 合同

未截断完整 body 才能登记完整 SHA256；超限只记录 prefix hash 与截断失败，绝不称完整原件。MIME只允许 JSON，解析失败/未知 schema 不接受 quote。原件若通过显式无敏感内容检查，则存入 WU-012 内容寻址 private BodyStore，来源 metadata 与派生 quote 分离，受 SOURCE_VALIDATION/当前计算/历史引用保护。拒绝记录响应 headers/Cookie/Token、账号和任意错误页面。若实际 JSON 不能证明可安全保留完整 body，保留结构化失败及不可用状态，不偷偷退回“投影就是 raw body”，须再提交精确 evidence 合同修正。

实现前必须根据实际公开 schema 提交闭合 schema/无敏感字段验证器及正反测试给独立 Reviewer；不能靠日志 redact 后自称原始字节。schema 固定后新未知字段 fail closed，body 不落盘。审批本提案只是允许申请该运输/evidence 角色，不批准尚未核实的来源事实。

## 拟议 IPCR 与验证范围

最小对齐 WU-017 / SOURCE-05 的 Security、source transport/evidence 检查；WU 编号、DAG、11字段、BOND-002 五类、产品/前端和 WU-018 不变。批准后按框架形成正式 ACR/IPCR work candidate → 精确独立 review → publication；再进行 SOURCE-05 原件/schema及语义验证。只有 SOURCE-05 新精确 PASS/0 material findings 后实施 WU-017、targeted tests、独立审查、fresh full backend regression 后集成。发布变更不能直接把 SOURCE-05 置 PASS。

## 审批之后仍必需的 SOURCE-05 缺口

provider=ChinaBond、quote institution=农行0002、投资者 buy=sellDirtyPrice/sell=buyDirtyPrice 已有 assessment 证据；full-price 页面标签已证实。但 price denominator/per100、quote币种、requested quotationDate与每个返回行日期绑定、curTimeStr时区/时间意义、无报价/暂停、不同正常周期/休市仍未闭合。`curTimeStr` 继续 TIME_ONLY_UNZONED，不拼日期/时区、不造 FRESH；合同100元面值不能证明 quote每100单位。bank official YTM、provider reported yield与calculated YTM三者分开。

ABC官方附件因已有安全DNS失败维持关闭；不降 TLS/SSRF、不重复同失败或引入付费/账户渠道。UDR-005 是有界用户风险接受，不是 source-granted permission；只做个人私有非商业用途，不转售/公开分发/feed/API，明确权威禁止拟议用途时停受影响路径。

## 用户决定

批准的对象是上述最小 SOURCE-05 匿名报价 POST 及生产原件合同变更范围，授权形成正式 ACR/IPCR 并审查；或保持当前 assessment-only 边界。没有审批前只发布本提案及其 readiness review，不实现或激活该运输路径。SOURCE-01/03/06、独立 WU、cleanup/scheduler/Release/Deployment/Gate8/Gate9 状态不因本提案改变。
