# WU040 工程实际集成与 metadata publication 独立审查

**PASS，实质发现 0（阻断 0、一般 0）。** 可对本次精确暂存 metadata 普通提交，并按既有 Owner 授权普通推送 main。批准范围仅为工程交付，不是 WU040 完成或 Owner 手工验收；尚未执行推送，推送后须另留 fresh 远端回执。

- HEAD / 已发生普通 merge：`063b413c18ab8445718eb623c6b5e97e50c7ea27`
- 父提交：`11e7ae81a792c2c66a02219b3c27632a2f2cca82`、`905f233eeacf9d6331453739a82fecdd18645d26`
- merge / Work tree：`23c7b2b0aa57aa4b4a37193b7ac5e0f9692fd3ed`
- 精确受审 staged tree：`0aecd96c20a685e985d8b79914f205a2ece091ec`
- 工程复审原件 SHA-256：`8db54d970cdb696d2d589c0e6869783569073df9e44b4e76ab9a1022fe825c61`

完整递归 Git tree/blob/mode 列表与 Work 一致。3936 项 index 通过只读 ls-files 取得后，在内存递归计算 staged tree；未调用 write-tree，未更改 index/refs/HEAD。暂存仅 11 项文档或证据；36 项索引逐项匹配 Git staged 原始字节、SHA-256、长度和外部原件，原 31 项保留。index 审查前后 SHA-256 均为 `491f042428f5e0d7807f416315786bce07934a6a37b1907aa39ec32799e53dce`。

MMA 只新增首位 `wu040_completion_publication`，原 48 个对象及原 JSON 后缀完整保留；封闭顶层 key 合同允许该新增层。人读图、README、进度和报告也保留旧正文，顶部明确旧 pending 的历史时点与当前覆盖关系。backend、frontend、ops/server 在 HEAD、Work、暂存树和74658829中完全一致；前端另外绑定520dd56，不宣称整个 main 已部署。metadata 没有改变代码、配置或拓扑事实。

107 项 JUnit 为零 failure/error/skip，原受测 source9a44603保留；后续仅 guard 模板和说明改变。OnFailure/OOMPolicy 与实际 exit1、handler成功、Web/Caddy停止、精确移除覆盖及HTTPS恢复回执一致。switch/rollback/resume保留89张稳定表及row/schema/body、期限与ACL。历史全量按原版本和分段边界继承，未宣称新全量、单进程全量或正式Gate1。

fresh只读远端观察：main仍为`11e7ae81a792c2c66a02219b3c27632a2f2cca82`；候选分支`wu040-completion-20261028`为`905f233eeacf9d6331453739a82fecdd18645d26`。基线是HEAD祖先，允许既有授权下普通推送；本报告不预报后续metadata SHA或推送结果。

正式进度必须保持 **38/44、WU001–WU038、WU040=false**。唯一剩余Owner动作是实际关闭Codex Desktop，随后在独立浏览器重新登录并读取总览、系统设置，再反馈真实结果；当前为`NOT_PERFORMED`，本审查不代签，不得记39/44。Gate5独立副本阻断、Gate8用户本人、Gate9生产未授权、MMA-PREDEPLOY未通过均保持。

本审查不重跑Linux测试、不操作服务，不证明回执时间后的主机状态或实际OOM/timeout；不扩大生产、来源、scheduler、GC、真实备份恢复、证书续期、期限或观察期范围。仅写本JSON及Markdown两份外部回执。
