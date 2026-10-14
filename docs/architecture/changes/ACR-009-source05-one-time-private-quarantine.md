# ACR-009 — 一次私有隔离完整 JSON 证据例外

Type: `ARCHITECTURE / SECURITY CHANGE / DOCS ONLY`。Authority: UDR-008及用户2026-10-14明确一次性授权；Product/Frontend V3、已发布Architecture V9。V9 immutable bodies/manifest留于Work parent，V10生效以ARCHITECTURE_MANIFEST为准。旧ACR-002/003/004/007不改写；本例外不赋予生产schema或K02准入。

## 唯一运输与机会

仅 https://www.chinabond.com.cn/dbiw/getCashAndNewIssueBondQuotation ，traderCode="0002"，既有固定七JSON字段和值，一个显式quotationDate；其他六值按ACR-007，日期只请求意图。exactly one fresh network opportunity，无日期范围/其他机构/host/path/generic URL/login/auth/client cookie/token/redirect/proxy bypass/retry。

保留所有DNS结果公网验证、numeric-IP连接及实际peer/public-IP验证、TLS证书/hostname verification、trust_env/ambient proxy关闭、现有connect5/read10秒及有界wall timeout、host至少5秒、最大2MiB。完整2xx严格application/json（可UTF-8 charset）才可隔离保存；非法JSON/重复键/非有限数/过深/超限/中断/错误MIME拒绝，完整hash与prefix hash分开。一次性不可退款marker先于network，即使运输失败也不换日期重试；具体工具/transport须独立exact-file安全审查及离线测试后才live。

## 存储与销毁合同

唯一raw位置为当前用户LOCALAPPDATA下独立PAM-Private-Quarantine目录，仓库/应用DB/BodyStore/测试/日志/云同步/backup/telemetry/chat之外。创建前检查解析绝对路径、非reparse/symlink/hardlink、非OneDrive等配置同步根及本项目backup set。禁止继承其他principal访问，当前用户SID为owner且仅其FullControl；capture和offline读取前重核目录/文件ACL，文件不允许其他用户read。设置not-content-indexed，raw文件不经截图/聊天/工具输出；禁止通用读raw命令。

保存原始完整字节，不过滤/重序列化冒充raw。单独记录capture timestamp/endpoint/request quotationDate/traderCode/MIME/byte length/SHA256/transport result；正常报告无raw field values。raw只在隔离目录等待离线review，无自动BodyStore导入、同步或backup。公开结构报告仅field names/types/nullability/counts/nesting/field-set/candidate roles及非敏感分类，不复制opaque ID/high-entropy/账户值。

若实际禁止凭据/密码/OTP/session-cookie/auth-token/private账户或其他禁止材料成立：立即停止SOURCE-05 raw-admission，不复制raw；在原私有目录对精确已验证capture文件以exclusive handle有界覆盖全部bytes、flush/fsync，然后unlink并验证文件缺席，进程释放raw/parsed对象，失败则保持受限隔离并报告销毁失败，绝不报告已销毁。操作仅该文件，非recursive删除。此是受限文件的操作销毁流程；SSD/NTFS底层残留不能保证法证擦除，不声称此保证。只保留非敏感SHA256/size/structural-failure分类/capture metadata，SOURCE-05 NOT_PASS/material incompatibility。不能降低security规则。

## 离线分析和后续准入

不增加网络。完整遍历root/rows全部值，列出每个顶层/报价字段的exact names、scalar/object/array/type/nullable/size/nesting、unique field sets、unexpected/unknown nesting、high entropy与opaque ID-like类别、credentials/session/token/cookie/account-user material。不能只扫描首触发后早退；实际K02键/关联值角色/后续内容完整检查，不能先假定误报。任何敏感值只在隔离环境检查，报告脱敏结构。

确认全raw仅可接受公共quote/service内容后，以该精确body定义strict schema：exact top-level/row fields、required/optional/nullable、scalar/nested types、bounded values、version、unknown-field policy。单次观察只能说明observed存在/可空，不能伪称所有未来variant已证明；未来unknown expansion fail closed。独立review raw结构、全敏感结论、exact proposed schema、K02解释、positive/negative fixtures。正反fixtures只用合成公共形状/虚拟敏感值，不把raw放fixtures。若真实证据证明exact benign字段，可提出最小rule-specific修正；敏感正例仍拒绝、真实shape良性接受、无全局allow-all、fresh security review。既有全局K02不由本ACR修改。

上述review完成后原body才可考虑正常private BodyStore admission，另有精确evidence contract/validator review，无自动复制。schema闭合不是SOURCE-05 PASS；仍需denominator/per100/currency/返回行业务日期/quotationDate binding/curTimeStr meaning/timezone/no-quote/one-sided/suspension/stale/多个真实normal cycles/holiday。TIME_ONLY_UNZONED不造datetime。UDR-005风险接受非明示许可；明确禁止拟议用途则停。exact SOURCE PASS+fresh零实质review后才017，quote-driven→bond_code→五类→018通用富集→完整输入计算，不hardcode六券。scheduler/cleanup/Release/Deployment/Gate8/Gate9无授权。

## 最小冻结集合

只改architecture README、MD、Security、Backup、Testing、ADR-009，新增ACR-009（V10共32正文：6 changed/1 new/25 inherited），UDR-008为独立批准记录。其余Product/Frontend V3、Plan V6、runtime、旧证据不变；Plan另以IPCR-006对齐SOURCE-05/WU-017的采集前置与准入分离。Work→frozen diff→fresh独立security review零实质→metadata-only publication→普通main/remote验证，无backend full。
