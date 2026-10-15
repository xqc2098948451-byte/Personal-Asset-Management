# SOURCE-05 最小真实观察准入提案（未执行）

状态：AUTHOR_PROPOSAL / NOT_ADMITTED / NOT_SCHEDULED。本提案不放宽十项 REQUIRED_BLOCKING、不修改冻结正文、不增加当前抓取权限、不授予 SOURCE PASS。root 可在已授权的新 transport 治理中形成精确机会清单并独立审查；不要求用户重复批准已明确授权的同一动作。对外发信仍是另一明确授权事项，本提案不能授权发送。

## 先采用文档路径

[官方问题草稿](SOURCE05-business-official-questions-20261015.md)应优先取得币种、日期/request binding、时区和异常/休市语义。观察只能证实实际一次返回及真正发布事件，不能单凭少数样本证明服务“永不回传旧值”、零值的普遍含义或全部交易日历。现有公开静态规则、UI 及本轮有界检索不足以自动闭合这些项。

明确的最小治理决定是：**业务语义继续 fail closed；优先取得官方精确合同，并为无法由合同替代的真实周期、必要非交易观察分配一次性有界机会。** 不把全部官方问题已回答作为独立、有明确目的的获准观察的额外前置；但未有日期/源时间证据的捕获不能计为合格周期。不建议把 UNKNOWN 改成默认 CNY、Shanghai 日期/时区、no-quote、停牌或 stale，也不建议用接受风险将 REQUIRED_BLOCKING 改为 optional。

## 观察的前置准入

以下条件全部有精确 review/普通集成证据后，才允许编写最终机会执行清单；本 lane 未证明它们已满足：

1. 新独立实现根的 production transport ADMITTED，保留所有 DNS/public-IP/peer/TLS/no-proxy/no-redirect/timeout/size 限制；旧 Wave8 stopped 候选不复用。
2. source/host 预算机制独立准入，稳定 source identity；调用方 DB/路径无法新增机会。预算显式留痕并覆盖失败机会、Retry-After、重启/多进程。
3. strict v1 和 exact issuerAcct 安全例外保持；其余 K02/未知结构 fail closed。
4. BodyStore 的独立 **pre-write** contract ADMITTED：transport/schema/sensitive validation、源 profile、request semantic identity、content hash、capture time、retention owner、validation/current/history/pin 保护齐全；无 valid contract 不写。
5. root 对具体机会的目的、exact request、最大次数、间隔、来源日历、stop rule 和保全范围完成 fresh 独立审查。scheduler 继续关闭。

没有上述准入时，现有 capture time、旧 raw hash 或本提案不能成为一次真实 quote 请求的替代许可。

## 一次性机会候选

建议的**总上限为 3 个机会**，是待审候选上限，非当前授权、非目标次数，也不承诺 3 次可闭合。最终清单须填入精确日期意图和窗口，绑定独立 source budget；不得凭本表直接运行。

| 候选机会 | 选择原则 | 唯一目的 | 成功后也不能额外声称 |
| --- | --- | --- | --- |
| N1 | 官方定义的一个正常发布日/窗口 | 取得一个可辨识且日期明确的真实发布事件 | 一份有效响应不是多个周期 |
| N2 | 官方定义的另一个正常发布日/窗口，距 N1 至少 1 小时；优先另一营业日 | 核对独立发布事件及留存/替换行为；与 N1 构成多个周期候选 | 仅 fetched_at 或 body hash 改变不能计作第二事件 |
| H1 | 仅当官方合同仍需现实验证时，选择一个已由同产品官方日历明确的非营业日；不扫描历史日期 | 验证该次非交易日 endpoint 真实行为 | 一次周末不能证明全部假期、调休日或所有券种 |

若官方合同已经足够闭合非交易响应语义，H1 删除，无替代机会。每个机会固定一次请求，无重试；任何失败也消耗机会，不自动补第四次。不得改 filter、券码、机构、历史日期或调用 download/detail 来制造空/单侧/暂停样本。没有自然出现的异常样本时，相应项继续依赖精确官方合同，不能把“没看到”写成“不存在”。

固定接口、方法和七请求字段/0002 由已审 source profile 决定；日期只表示 Shanghai business-date **intent**。这不证明返回行日期或 curTimeStr 时区，不能用于填补 NULL。08:00–19:00/每小时最多一次/每日最多 12 机会仍仅是未来 scheduler 上限；候选观察须服从更窄的本次清单/Retry-After，并无 scheduler 激活。

## 判据与停止规则

一个合格周期必须有可信的真实发布事件证据，能识别其所属业务日期与发布时间/事件标识，并解释该事件属于正常发布；保全 accepted response hash、源 profile、request semantic identity 和经准入内容的对应。两次不同 fetched_at、不同内容 hash、HTTP Date 或浏览器日期均不单独计数。若有价格/发布时间变化，也必须先解决其日期、源时间与事件意义；官方文字说明本身不计真实观察。

S05-R08 至少需要多个独立真实事件，最终“足够”由 exact SOURCE-05 独立审查裁定；达到次数上限不自动 PASS。其他九项独立裁定，不用观察次数捆绑闭合。

任何 DNS/TLS/peer、HTTP状态/Retry-After、body大小/超时、schema/K02、pre-write 或预算条件失败即停止该清单，不绕过、不复制 quarantine、不弱化断言。命中新的未知字段/敏感结构时，只保留允许的安全失败元数据并走独立安全评估；不临时接纳新schema。机会用尽且证据仍不足，准确汇报现有 blocker 及缺少的官方回复，不延长轮询。

## 当前决定记录

当前十项 blocker=10；currency/timezone UNKNOWN、row date NULL-only-observed、request binding NOT_PROVEN、curTimeStr TIME_ONLY_UNZONED、normal cycles=0。transport/BodyStore 的独立准入与实际观察执行均不在本 docs-only 提交中。无自动任务、无后台等待、无已预约日期、无新增 raw capture。SOURCE05 NOT_PASS，WU017未实施，scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/9 UNCLAIMED，server NOT_AUTHORIZED。
