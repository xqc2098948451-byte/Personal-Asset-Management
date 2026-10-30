# 债券报价导航超时修复

现场单次诊断在2026-10-30T13:55:43Z记录：浏览器启动和初始化成功，Page.navigate出现CDP_TIMEOUT，报价POST0，未发布报价。错误不是网页展示层导致。代码在启用Fetch拦截后，同步等待导航返回，却把Fetch.requestPaused只加入队列，导航又等待请求继续，形成相互等待。离线协议回归用例在旧实现失败，修复后可先处理暂停请求，再接收导航回复。

修复仅在等待CDP命令响应时泵送原有事件处理器，嵌套命令共用父deadline，发送每个管道片段前检查剩余期限；未放宽重定向、匿名、Cookie、请求体、单POST、2MiB响应、12MiB页面、TLS或浏览器sandbox限制。沿用原响应类型和原采集/入库协议，失败回收同一临时浏览器。运行扩展只对明确的SOURCE_CAPTURE_FAILED追加闭合诊断类别，不掩盖后续存储、围栏或报告错误。

本地定向494项通过；3项既有Linux原始存储用例在Windows不计通过，原失败记录保留。本轮没有重跑全量、原加密恢复或来源全体请求。原CDP FD3/4 exec helper字节保持。

部署采用独立manifest封存的新SOURCE05 provider扩展，原a22/RC9ff封存不改。原唯一scheduler只变更启动入口，标准六handler中仅报价capture替换，仍经原JobRun范围、SourceCoordinator、已准入小时、版本、发布事务和收据。其他五handler、来源与作业定义、原S/E、数据库schema保持。自然排空后重启同一scheduler，租约代次按正常重启推进，不移动游标或伪造时钟。网页和Caddy不变。观察器scheduler单元pin随后前移，原自动化节奏保持。

Owner已授权修复后一次采集验证。当前夜间正式调度窗口外，只做一次有界手工抓取验证：独立诊断账本、不修改正常窗口/时钟/来源债务/正式账本；同官方UI、农行0002与实际业务日，保留单POST和原限额，不将诊断结果冒充正式JobRun入库。现场抓取、校验、发布状态在执行后分别记录。尚不宣称真实采集通过或来源故障已关闭。

正式40/44、WU042待验收、Gate5/8/9及其余开放问题保持。私有实施证据在 `D:/Asset Manage/pam-source05-navigation-fix-20261030/`。

首次修复后现场导航约0.577秒完成，但后续UI_CAPTURE_TIMEOUT、POST0，未发布；失败记录保留。禁止POST的只读DOM观测确认官方页面ready complete，Banks0002实际存在但隐藏。第二项修复只在隐藏农业银行radio具备name= Banks及唯一关联、文字为农业银行的可见label时通过该label取得点击坐标；其他银行和不关联label不作替代，不增加接口或放宽请求。真实Edge合成DOM四项检查旧实现失败、新实现通过，494项相关定向检查仍通过；现场新结果待另行记录。

进一步对照原官方HTML，结果标题位于含银行/日期span的b节点，旧leaf-only提取不能得到完整标题。运行流程抽为共享capture_run，只有标题文本改为读取b节点的完整规范化文本，原精确正则、日期/URL/银行/行序及响应身份匹配保持；嵌套标题与错误银行的两项真实Edge合成检查通过。仅含label修复的R2包只落盘未启用，没有切换调度器或再次采集；合并label与标题修复的独立包另作实际验证。

R3真实验证已完成银行/日期控件两次点击，仍未取得日期格，UI_CAPTURE_TIMEOUT、POST0。零POST日历观测回收了空iframe及语言资源en.js的404。新增普通中文浏览器语言设置：先读取并保留实际stock UA，仅设置Accept-Language和navigator语言为zh-CN；不换UA、不放宽请求。日历年份/月份显式接受中文显示，仍匹配唯一目标年月日并拒绝禁用或其他月份日期。真实Edge零网络回归证明原UA保持及五项日期约束，定向496项通过。原10月30日夜间诊断期限已失效，不重放；后续如验证原业务日，真实10月31日墙钟与10月30日查询日期分别记录，不伪造时钟、不当作新业务周期或正式入库。

## 最终现场实际记录

代码main bedd7343dfdec84d32bb1ab541c6db7ed2c420c8。R4部署在 2026-10-30T16:26:57.354057+00:00 完成，当前唯一scheduler PID 1026794/lease25；web979371/Caddy979421保持，三临时cgroup排空，原6job定义、7config/profile/月窗核对一致。R2仅create-only落盘，未切换、未运行采集。

现场单次验证通过：HTTP 200，响应147行，官方UI日期、银行、行序和响应身份绑定校验通过。 验证完成于 2026-10-30T16:28:49.951651+00:00，报价POST 1，临时浏览器目录与cgroup均排空，三服务/四timer active、STOP absent。正式10月30日日尝试2/10月31日日尝试0及来源/策略/主机generation7保持；诊断不出版，正式报价仍0只，后续正常槽发布须另核验。

496项相关定向测试与真实Edge十一项合成DOM检查及语言/UA核对通过，3项Linux存储用例未在Windows计通过。原导航失败、R1 UI超时、观测SSH断开及中间collection错误留存；观测结果已从主机真实回收，不重放。无全量重测、加密恢复、来源范围/频率扩展、月窗重置或生产权限变更。观察器只前移当前scheduler pin与原pam prompt并工具回读，原名称/计划/状态/目标/quiet不变，未执行weekly/crypto。

[实际结果](evidence/SOURCE05-NAVIGATION-FIX-20261030/actual-deployment.json)，[显式运行差异](evidence/SOURCE05-NAVIGATION-FIX-20261030/runtime-map-amendment.json)。
