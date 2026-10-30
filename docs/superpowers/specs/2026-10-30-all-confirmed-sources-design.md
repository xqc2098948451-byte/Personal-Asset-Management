# 已确认数据源的真实运行接入

Owner 2026-10-30明确要求“启用所有确认的数据源”，并指出采集时间早已确认。本次修正此前把六持仓验收范围沿用为全部业务试运行的遗漏；既有授权足以继续实施，不再重复询问同项选择。

## 交付范围

- SOURCE01：保留6持仓官方管理人净值；接入此前逐码确认的23个人民币候选份额净值，与持仓重叠3码，共26唯一码。遵循此前USD不要求的选择，不把79身份映射冒称79条净值合同。
- SOURCE02：23父基金、79份额的身份/分类/管理人/法律与直销规则；保留690官方字段与21 Owner default的来源层次。导入封存批次只算初始资料，后续必须实际请求已确认EID路径并记录本次检查/变化/失败。
- SOURCE04：79份额的申购状态/限额。当前事实日期与本次检查日期分开；完整目录/已支持文档规则才能发布，未知新公告保留旧值并显式标记待解析，不能把旧快照改日期当新事实。
- SOURCE05：已确认中债网农业银行0002柜台现券报价、现有五类债券；真正同次UI选日/机构与XHR原始响应绑定，不拼接两次请求，不猜报价日、币种、侧向、期限或YTM。
- SOURCE06：7个已确认代码的实际官方GET和dated条款事实；不是所有债券完整合同。精确过滤配置codes，按北京时间处理业务日，缺惯例保持不可评估。
- SOURCE03：既有CLOSED_AS_ALLOWED/无已准入live producer如实显示。该项不是一个可通过打开开关变成实时数据的已确认来源，不引入新FX/指数/黄金行情站点。

## 时间、预算和不变条件

- 沿用UDR006：Asia/Shanghai 08:00–19:00，小时机会、每来源范围最多12/日，来源更低限额与退避优先；同来源多个代码是一个有界批次，不拆成多个来源规避预算。
- 来源job interval=3600，未来next_slot对齐整点，保留旧NAV id/start_at、原配置原像及全部旧运行记录；通过有审计的配置版本CAS前向切换，不回填错过机会。估值继续300秒。
- 调度只有一个worker，整点机会允许有限排队与批次完成宽限，最长900秒；19点为最后机会，不新增20点/收盘机会，不能把每分钟空检查算采集。过时机会记录跳过。
- 既有S=2026-10-29T16:08:51.590327Z、E=2026-11-29T16:08:51.590327Z原字节不改；各来源另记真实启用/首次成功时间，后接来源不冒称观察满一个月。
- 同主机/IP/443/免费证书/500GB；业务992MiB99%+唯一停止16MiB1%，code4GiB/private2GiB/free10GiB；无新付费、生产、自动原文GC、全量重跑或关机。
- 个人恢复点不自动删除。来源修订若必须额外一次一致性备份，可将32点上限前向调整为34，仍先证明总private预算；禁止把额外点藏出计量。修订恢复验证优先复用已有pair，不重复产生点。

## 接线方式

采用一次明确的ALL_CONFIRMED运行修订，复用原transport/adapter/publisher/scheduler/backup。相比“只改JSON开关”，需要补真实HTTP和备份闭包；相比重做来源研究，不重复已确认的23/79/26/7/0002范围。不能继续使用原six-NAV断言宣称新范围已验证。

1. 基金代码在新 `pam.market.confirmed_funds` 中，目录在固定版本资源。精确EID query/host/path/code/fundId/分页/日期有界，优先验证HTTPS；如原已确认官方HTTP确实仍必需，仅允许该已确认公共EID路径，旧HTTPS/TLS合同不放宽到其他来源。无cookie/auth/proxy/redirect，host串行至少5.1秒，不重试风暴。
2. 接口 `ConfirmedFundCollectors(store, owners, *, scope_checker, clock, client=None)` 的 `nav(context)`、`universe(context)`、`constraints(context)` 返回真实 `JobOutcome`，使用已有commit_batch发布。候选NAV使用已确认的详情标签与币种，不能猜A/C。六持仓原合同保留。
3. 债券代码在 `pam.market.confirmed_bonds`；工厂 `ConfirmedBondCollectors(store, owners, *, scope_checker, clock, quote_capture=None)` 的 `quotes(context)`、`contracts(context)`。SOURCE05捕获器返回 `MatchedQuoteCapture(candidate, date_binding, ui_evidence)`，必须来自同次真实请求和UI。若需浏览器，使用服务器有沙箱的专用headless二进制/CDP pipe，不关闭沙箱、不开放调试端口；管理员依赖脚本另行限定准备。SOURCE06不允许越出7码。
4. 来源run报告存 `data/source-collection`：不可变run回执+原子latest指针，字段只含来源/实际时间/业务日期/计数/状态/原件hash/ref/原因/发布指针。`write_collection_report(profile, context, report)` 只能在DB发布成功后或真实失败后写；GET核对对应DB指针，不能由外部任意字符串伪造成功。预算继续由持久来源机会账本负责。
5. profile保持V2兼容，新增显式ALL_CONFIRMED flavor及封闭来源目录引用。修订authority/manifest引用旧start/lifetime/acceptance原SHA和实际S/E；执行回执绑定新profile/scope/contract/RC/集成/各来源启用时间。不调用旧start/accept，不改旧证据。新增四任务，旧NAV config_version前向CAS、旧valuation保持。
6. MARKET_LATEST仅扩展实际current业务表及必要保护闭包、原文和完成态PUBLISHED intent；不把个人/整个运行DB/旧普通市场史塞入市场包，临时意图与来源运行状态不恢复成活动态。原NAV-only格式保留，新格式明确版本分派。
7. API/UI复用原页面信息布局，补基金池净值、真实检查/采集日期、来源启用与最近状态。ARCHIVED_ACCEPTED、UNCHANGED_RECONFIRMED、PARTIAL/FAILED与真正新事实分开，null不补零。

## 接受标准

定向测试覆盖新路由/解析/预算、旧合同兼容、闭包恢复、S/E lineage、范围CAS和API/UI；保留Windows触发Linux-only的既有失败原件，不绕平台门槛。独立审查后同机部署，新空目标真实加密恢复和受限真实采集验证。以每来源实际请求、原件、入库指针和页面读取为依据报告覆盖；不得用enabled=true、离线快照重放或job空成功代替真实采集。
