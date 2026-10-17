# FUND FINAL IDENTIFICATION — DIRECT CSRC EID PASS

RESULT = FUND_EID_FINAL_PASS_CANDIDATE_REVIEW_REQUIRED

输入：固定 reconciliation 的 1,715 个唯一 primary_code；已直接查询 1715 个。截止日：2026-06-30。基金外部来源仅 eid.csrc.gov.cn。

| 状态 | 数量 |
| --- | ---: |
| EID_TARGET_SP500 | 0 |
| EID_TARGET_NASDAQ100 | 0 |
| EID_NON_TARGET_PROVEN | 1259 |
| EID_TARGET_INDEX_CHANNEL_UNRESOLVED | 0 |
| EID_INFORMATION_INSUFFICIENT | 456 |
| EID_NO_INFORMATION | 0 |
| EID_QUERY_TECHNICAL_FAILURE | 0 |

EID 闭合 1259 只；官网补证集合 456 只。七状态守恒 1,715，重复、遗漏、额外代码均为零。

Known39 指数识别 39/39，误排 0；Known159 误保留为目标 0。

## 证据与判定

每个输入均从 primary_code 精确查询基金目录。基金详情页的正式名称按用户第11条可直接证明互斥身份，并结合已保留的2026中期目录身份；仅简称、普通主题、平台股票类别或缺少指数词不能证明主动。FOF须有明确主动身份或自身基金选择、动态配置等正面策略；目标风险/目标日期名称单独不作主动排除证据。
已有截止日/名称冲突继续保留；新增可见类别、结构、指数或生效日冲突同样保留。当前详情页未标为历史快照，个别基金完整历史更名时间线未重建；当前名称不会用于覆盖已知截止日冲突。
需要正文时读取与精确主代码关联的2026年中期报告，仅使用自身简介、投资目标和投资策略；目标ETF块与自身字段分开。业绩比较基准与普通持仓不建立跟踪关系。指定目标ETF的递归仅沿EID自身证据和精确代码继续。
EID_NO_INFORMATION必须有成功空基金目录与成功空全年度XBRL报告目录；缺页、超时、HTTP错误和解析失败不会成为无信息或负面证据。报告正文不存在与传输技术失败分别记录。

## 请求与原始保存

请求 5505 次；有效响应 5501，失败尝试 4，重试 4。其中完整HTTP 200/302响应 5505 次，应用层无效尝试 4 次。最短起始间隔 5.403496 秒；最短结束到下次起始 5.100071 秒。单一请求器、匿名、无代理、无自动重定向。

原始证据根目录：`D:\Asset Manage\fund-eid-final-pass-evidence-20261016`。证据CSV保留URL、参数、时间、状态、精确代码、fundId、uploadInfoId、报告期、定位及原始文件SHA256；原始文件未改写。

早期采集日志script_sha256字段为请求时磁盘脚本哈希；运行中增加过一个未执行的资源缺失分支。执行版本的追加绑定保存在control-events，不重写旧日志；后续进程在导入时固定脚本哈希并记录PID。响应字节及其SHA256未受影响。

补查期间发现一次旧进程已退出而锁文件残留；确认旧PID不存在、请求开始与完成记录完整配对且无在途请求后，保留旧锁与恢复事件，按已有成功查询检查点恢复。未将进程中断解释为基金无信息或负面证据。

## 独立审查与后续

独立accuracy review待对精确候选完成。未push、未merge，未访问管理人官网。
RETURN_TO_OWNER_FOR_MANAGER_SITE_FINAL_CLOSURE
