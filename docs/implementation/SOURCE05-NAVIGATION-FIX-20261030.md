# 债券报价导航超时修复

现场单次诊断在2026-10-30T13:55:43Z记录：浏览器启动和初始化成功，Page.navigate出现CDP_TIMEOUT，报价POST0，未发布报价。错误不是网页展示层导致。代码在启用Fetch拦截后，同步等待导航返回，却把Fetch.requestPaused只加入队列，导航又等待请求继续，形成相互等待。离线协议回归用例在旧实现失败，修复后可先处理暂停请求，再接收导航回复。

修复仅在等待CDP命令响应时泵送原有事件处理器，嵌套命令共用父deadline，发送每个管道片段前检查剩余期限；未放宽重定向、匿名、Cookie、请求体、单POST、2MiB响应、12MiB页面、TLS或浏览器sandbox限制。沿用原响应类型和原采集/入库协议，失败回收同一临时浏览器。运行扩展只对明确的SOURCE_CAPTURE_FAILED追加闭合诊断类别，不掩盖后续存储、围栏或报告错误。

本地定向494项通过；3项既有Linux原始存储用例在Windows不计通过，原失败记录保留。本轮没有重跑全量、原加密恢复或来源全体请求。原CDP FD3/4 exec helper字节保持。

部署采用独立manifest封存的新SOURCE05 provider扩展，原a22/RC9ff封存不改。原唯一scheduler只变更启动入口，标准六handler中仅报价capture替换，仍经原JobRun范围、SourceCoordinator、已准入小时、版本、发布事务和收据。其他五handler、来源与作业定义、原S/E、数据库schema保持。自然排空后重启同一scheduler，租约代次按正常重启推进，不移动游标或伪造时钟。网页和Caddy不变。观察器scheduler单元pin随后前移，原自动化节奏保持。

Owner已授权修复后一次采集验证。当前夜间正式调度窗口外，只做一次有界手工抓取验证：独立诊断账本、不修改正常窗口/时钟/来源债务/正式账本；同官方UI、农行0002与实际业务日，保留单POST和原限额，不将诊断结果冒充正式JobRun入库。现场抓取、校验、发布状态在执行后分别记录。尚不宣称真实采集通过或来源故障已关闭。

正式40/44、WU042待验收、Gate5/8/9及其余开放问题保持。私有实施证据在 `D:/Asset Manage/pam-source05-navigation-fix-20261030/`。

首次修复后现场导航约0.577秒完成，但后续UI_CAPTURE_TIMEOUT、POST0，未发布；失败记录保留。禁止POST的只读DOM观测确认官方页面ready complete，Banks0002实际存在但隐藏。第二项修复只在隐藏农业银行radio具备name= Banks及唯一关联、文字为农业银行的可见label时通过该label取得点击坐标；其他银行和不关联label不作替代，不增加接口或放宽请求。真实Edge合成DOM四项检查旧实现失败、新实现通过，494项相关定向检查仍通过；现场新结果待另行记录。
