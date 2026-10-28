# WU040 工程集成候选最终复审

**结论：PASS，仅批准工程交付的普通集成。** 正式进度保持 **38/44**，WU040仍未完成；本审查不代签Owner关闭Codex Desktop后的重新登录动作。

- BASE：`11e7ae81a792c2c66a02219b3c27632a2f2cca82`
- HEAD：`905f233eeacf9d6331453739a82fecdd18645d26`
- TREE：`23c7b2b0aa57aa4b4a37193b7ac5e0f9692fd3ed`
- 阻断发现：0；一般发现：0。

## 初审问题关闭

RUNTIME-01 已由74658829的 `OnFailure=pam-test-expiry.service` 与 `OOMPolicy=stop` 关闭。现有处理器仅停止受限Web/Caddy。实际 `/bin/false` 注入回执显示失败处理器执行成功、两服务inactive，随后精确移除覆盖、正常guard成功及可信HTTPS恢复。未执行真实OOM/timeout注入，报告如实说明。

## 核验结果

31个证据索引项的Git blob长度/SHA-256及本地原始字节一致，原失败与旧schema验证回执保留。390包文件逐项来源核对：34原字节相同、356仅LF→CRLF表示差异，其他差异0；107项原受测提交仍为9a44603，之后包内仅guard模板改变并由实际失败/恢复验证覆盖。

最终schema哈希绑定Git及实际部署LF字节，与RC模板哈希一致；旧Windows CRLF哈希明确单列。RC的migration/calculator/adapter/ops、锁与既有3文件dist绑定成立。4个渲染unit哈希可从74658829模板独立重现，与resume/RC一致。当前backend/pam、frontend、ops树与部署74658829一致；应用树仍等于f52c8b7，前端等于520dd56。

两个实际artifact的封闭schema关键字验证通过。MMA旧47对象与原JSON正文后缀保留，新增层区分真实部署backend/frontend与尚待普通集成的main。实际资源上限合计1008MiB/单CPU100%；switch/rollback/resume回执保持89张稳定业务表、schema/body及原期限、Caddy配置。SSH断开后的稳定systemd进程、可信HTTPS重新登录/14GET、ACL/私有路径证据相互一致；Caddy的proc访问EACCES如实披露。

源码/回执明确保留固定两个私有日志和最多3归档、copytruncate竞态、无业务清理/调度/来源/真实备份恢复；不放行Gate1/5/8/9。报告、RC/status、MMA统一保持`wu040_complete=false`、38/44、`NOT_PERFORMED`。

## Declined to judge

- Owner实际关闭Codex并独立浏览器重新登录：未执行，不由本审查代签；WU040正式完成仍阻断。
- 实际OOM/timeout耗尽注入：未执行，仅接受配置失效路由及真实exit-code处理器验证，不扩大实测结论。
- 未来main merge/push与fresh远端一致性：本次仅批准精确工程候选，集成后仍需真实tree/blob/ref回执。
- 生产及Gate1/5/8/9、真实来源/调度/GC/业务备份恢复/观察期起点：不在本审查授权范围。
- 新全量回归、跨段顺序、未来证书续期及回执时间之后的主机现状：未由审查者新执行，保留原证据范围。

审查方式为本地只读源码、哈希、schema及回执一致性核验，未远端操作服务或重跑Linux套件。工作树在最终核对时clean；只写指定外部final回执，初审FAIL原件保留。
