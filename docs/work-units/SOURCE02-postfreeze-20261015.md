# SOURCE-02 post-freeze：官方 EID / QDII 及精确法律向量候选

起点 `a84d0eb37ae382cdd591f26d487cf7ef8a29acd6`，分支 `postfreeze-source02-20261015`。本包只有新增证据文档与确定性交叉表；**SOURCE-02 NOT_PASS，production/current-use/adapter NOT_ADMITTED，fresh exact 独立审查待进行**。不实施 WU-014/016，不修改冻结正文、历史证据、accepted manifest、runtime 或 `.gpt-codex`。

## 官方入口与权限范围

用户本波 §12 明确指定 `http://eid.csrc.gov.cn/fund/disclose/index.html`，要求有界核查入口、公开查询机制与法律披露。本次 HTTP GET 和三个公开 UI read-query POST 只用于这一独立 discovery/证据评估，没有接入生产 PublicHTTP、SourceRegistry、业务 DB、BodyStore 或 scheduler；不据此扩大冻结 generic GET / HTTPS 生产合同，也不称全波满足生产 transport 准入。

已查 MD-03、MD-09、SEC-04 及 Plan V11：生产 collector 的 reviewed anonymous host / source registry、安全取得、无绕认证等边界保持。本作者没有在这些相关条款中找到把用户本次明确指定的独立公开查询评估一概禁止的明文；这一适用范围判断仍须独立 review，不以泛授权覆盖具体禁止。历史 HTTPS-only assessment 事实保留，没有改写为当时 HTTP 成功。EID 原始 HTTP 内容不具备 HTTPS 传输认证，原件内容只能按此限制受审，不能授予生产 HTTP 例外。

新观察与旧失败分开：

- [用户原始 EID 入口](http://eid.csrc.gov.cn/fund/disclose/index.html)本地单次 GET 返回 HTTP200、10,179 bytes，`2026-10-15T07:25:30.950424+00:00`，SHA256 `262972ae0428edbbed91c2a4d31655335c49d5d0268d1c96e9d2663627d31f12`，观察 peer `120.220.81.175:80`。没有 Location，不称观察到了 HTTP→HTTPS 重定向。
- 对应 HTTPS 本地单次 ConnectError；web 工具也未给可读 EID。未关闭 TLS 验证、未改代理/DNS、未认证、未跟随降级重定向。
- 页面实际链接的 index.js、净值/公告子页面及公开查询元数据已完整保全。官方 `fundTypeList` 明确 `6020-6050 = QDII`。此分类来自官方字段，不来自简称包含“QDII”。
- exact code `019736` 的公开 validate 返回 `fundId=13697`，其详情页和实际公开 PDF 链接成功取得。UI 提供代码或名称输入；本次未单独测试法律全名输入。公告元数据实际暴露招募、合同、托管、概要、年/中/季报、净值、暂停/恢复、份额变更等类别。
- 已读首页、主体信息、净值、公告模板与实际脚本。取得的主体信息目录是机构目录；首页 autocomplete 只是 `q` 关键词、minLength4，未调用、未当分类清单。在这些已取页面中未找到独立按类型查询的基础基金全集接口，不等于证明该接口不存在。

当前 [CSRC 法律声明](https://www.csrc.gov.cn/csrc/c100227/c1362477/content.shtml)通过正常验证 TLS 取得，SHA256 `5327dd1ab6123165b1185fa2c0d19bf84baae3fc26d936da3373596f03d36c92`，13,514 bytes。声明保留版权，限制未经许可的更改/销售/租赁并不保证信息永不变。本包不推断获得 automated-use 明示许可，不要求来源永久稳定；当前有界用途、HTTP 安全路径及 adapter/自动刷新准入仍未通过。

## 固定快照与可证明的查询结果

重新校验既有 CSRC XLSX 原件 SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`，1,062,379 bytes；用 ZIP/XML 重新读取 `Sheet1!B3:D14172`，14,170 个唯一主代码，逐行与既有受审投影一致。日期保持 cutoff `2026-06-30`、official issue field `2026-07-19`、web PubDate/generated `2026-08-22 19:47:19`，不合并、不推时区。

| 实际公开查询 | 完整分页结果 | 精确去重 / fixed code 交集 |
| --- | --- | --- |
| QDII 类型 + 净值日 2026-06-30 | 41 页；每页20，末页6；总量始终806 | 806 唯一 NAV record id；327 fund id；599 display code；207 个主显示码同时有母行/A行。fixed 主代码与 display code exact join 为326 |
| QDII 类型 + 2026中期报告 | 17 页；每页20，末页4；总量始终324 | 324 唯一报告 id / fund id / 显式 fundCode；fixed 主代码交集323 |

所有页的起止 record id、原件 hash、URL/完整 query、真实 start/end/fetched 时间、DNS/peer、返回大小与类型均在同名 JSON；没有以更大 page size 绕 UI 的20行分页。NAV 中的 `classification=2030-1030` 母行共327，其 code 与324个中报显式主码全部一致；两者差集仅 `018336 / 026492 / 027205`，不从没有中报推断非QDII或无效。没有重复 record id 或跨 fund id 的同 display code 冲突。

326 只是**本次 dated-NAV 查询的 display code 与 CSRC 主代码的逐码交集**；不是已证明的完整官方 QDII 截止日交集。行内 fundType 是捕获时返回的官方分类，未取得其历史 effective-date 语义、全部无净值/清盘/报告豁免覆盖声明。旧 AMAC 342 统计口径不能替代码清单，不能用差15或差16生成缺失基金或非QDII排除。

`025587` 同时出现在两组 EID 查询中，却不在 fixed CSRC code set；其详情合同生效日是 **2025-11-26**，因此不能称快照后新增，差异原因仍 UNKNOWN。`027379` 实际在 fixed，详情合同生效日 **2026-06-02**，同样不能按代码大小称快照后产品。两详情完整原件和 locator 在 JSON。

本包 [classification overlay](SOURCE02-postfreeze-20261015-classification-overlay.csv) 有326行，仅为新官方分类关联候选；与原14,170行 fixed 投影按精确六位码左连接即可确定性覆盖所有 fixed 行。未匹配的13,844行继续保留未决，不作非QDII或非目标排除。当前元数据 QDII 状态与 cutoff 法律状态分列；后者仅对本次实际核对的四份2026中报作新断言，不撤销其他既有法律事实。旧307 discovery、38目标关系候选、13/13联接及40/40管理人证据原样保留。

完整官方 QDII 数、完整 cutoff 交集、S&P500 / Nasdaq100 / 合计目标数、required OTC share数仍全部 **UNKNOWN**。

## 具体关闭的法律证据缺口

以下都是 EID 实际详情/目录公开链接返回的完整 `application/pdf` 原字节，外部私有保全。它们补的是 fixed-date 法律事实；不是当前个人自身直销可申购证明。

| 基金 | 完整2026中报原件 / PDF页数 | 2026-06-30披露向量，物理P5 |
| --- | --- | --- |
| 019736 | [EID 1559940](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1559940)，SHA256 `84416a6297141e795d90ec0e13d5f846904a9804ab5479d4b2000892957ed985`；61页 | A019736 / C019737，均明确人民币；主码、法律名及宝盈管理人同表 |
| 007721 | [EID 1563351](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1563351)，`97fe12d928940b76fc15df06fe09d01148100854887a75f121374b72a9dc75ee`；62页 | A007721 / C007722 / D022523 |
| 018043 | [EID 1563506](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1563506)，`cf3d1aa2e84e7434f58ca917758f966d0ed06bdf1eb77ad6bcc34b850d7d912f`；75页 | A018043 / C018044 / D022525 |
| 019524 | [EID 1570989](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1570989)，`333742b438af6dee9f774f34c64ea227fab5de3158488f29052e8ef578beb147`；56页 | A019524 / C019525 / I022664 |

后三者币种复用已受审精确份额法律证据；不以报表“人民币元”财务单位推交易币种。它们的 fixed-date 已知向量连续性取得新中报支持，但最终 required OTC vector / personal own-direct / current predicates 未因此全部闭合。513110继续作为已证场内目标ETF，不造OTC A/C/USD。

019736 是本次实质新增目标候选：[2026更新招募](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1445514)完整166页，SHA256 `e8d918054e8c8e34f4e48defc05a16163862b6fd12c4da60b87b73be642c7be0`；物理P3/P26明确 tracked index 为 Nasdaq100，属于法律标的定义，未用混合 benchmark 关键词替代。P57/P67明确当时只开通人民币发售/销售，美元仅为未来可开通业务；不从通用美元条款虚构实际代码。中报P5同时给出A/C代码和人民币，补成 fixed-date 两类披露向量。原38个已知目标关系候选加本新增为39个候选，完整总数仍 UNKNOWN。招募个人/投资者定义、募集对象及直销机构身份是有限历史事实，不冒称当前成功管理人来源检查。

已取得的一份经理公司合并“业绩比较基准修订”公告没有检出019736/Nasdaq100适用行，不能因它显示在产品页就认定适用本基金；未用于变更该 target 或 cutoff。先前 BY 官网超时和搜索摘录继续只是失败/lead，不作法律原件证明。

## 既有当前状态与剩余缺口

82行继承 `22 / 0 / 27 / 18 / 15`：官方当前正面22、absence0、临时排除27、不适格18、未决15。本次没有新的成功当前 manager-source 检查，不使用 absence rule，不把新增历史向量11个份额并入82行或改写其分母。

15个未决仍为：`003718,003722,012860,012861,012870,012871,016452,016453,017028,017642,019175,021000,160213,161125,161130`。南方三行历史自身直销不重证；易方达币种/渠道连续性、国泰个人适用/current、摩根美元现钞/019175币种冲突等原缺口保持，未用EID NAV替 manager 当前购买状态。

继续阻断 SOURCE-02 的具体事项：完整官方 cutoff 分类/覆盖及 CSRC 差异；全部法律 target与required shares精确计数；当前必要个人自身直销状态；安全 current-use/adapter/原子失败安全自动刷新能力；fresh exact 独立审查。没有通过SOURCE-02前不实施014/016。

## 采集过程偏差：不能声称全局5秒合格

本次本地84个单次 assessment事件：81完整响应、3失败；其中EID81事件（80个HTTP完整响应、1个HTTPS失败）。公开 UI POST 仅三个：净值过滤元数据、公告过滤元数据、019736 validate。web工具6次调用、15条search query、7个open目标仅记录可见工具输出，其内部HTTP/重试/peer不可观察。

各脚本内部采用5秒间隔，但17页中报脚本运行尾段与另一个两模板脚本重叠，缺少共享host limiter。真实EID相邻 start最小 **0.188093秒**，前项 end→下项start最小 **-0.262092秒**，有4个 end→start小于5秒的边界，其中2个实际重叠。精确事件在 JSON `acquisition.gap_violations`。这是既成独立assessment过程偏差，不能重抓来修补历史；已停止全部采集，后续只有离线工作。没有生产准入、SOURCE-05机会或其根失败计数变化，更不改写任何STOP历史。

时间保留原日志显式offset，不因字段名为 `*_utc` 而删改offset；若引用日志含 `+08:00`，应先换算同一instant再按UTC审计，不能把它当成另一时刻。本波采集脚本实际写入 `+00:00`；相邻间隔计算使用offset-aware datetime，未重写旧日志。

原字节hash、公开页面/脚本实际关联及离线交叉事实可分别受审；采集过程不合格不能被描述为准入通过，也不凭它把原件改成不存在。HTTP真实性限制和当前使用边界仍单列阻断。当前没有可发布的完整业务manifest。

## 复现与验证

外部私有目录 `D:/Asset Manage/postfreeze-development-evidence-20261015/source02`；目录内容写入前设置当前SID专有、protected DACL。完整请求回执、raw hash、脚本与工具输出、派生文本及关键页PNG保留；`WEB_TOOL_TEXT_ONLY` 的hash不是官方PDF hash。机器包逐文档保存准确URL、时间、大小、MIME、原件及文本hash。Poppler有Symbol/ArialUnicode替代字体提示，已看关键页中文/代码/列映射；PDF提取不替视觉核验。

外部 `build-package.py` 重新校验XLSX、所有81原件hash/size，验证41/17分页总量/页边界/全局unique、types/dates/代码冲突、fixed exact join及三个差集，并生成[806行NAV表](SOURCE02-postfreeze-20261015-nav.csv)、[324行中报目录](SOURCE02-postfreeze-20261015-interim-catalog.csv)、326行overlay与[机器包](SOURCE02-postfreeze-20261015.json)。作者验证记录另存外部，绑定生成器及输出hash。旧输入Git blob绑定随机器包保存。64 frozen bodies逐blob核对及 `git diff --check`在提交前执行；backend tree仍 `ccccfc77c8c7a7dc78e59707830e12bdd15d677d`。本包不含runtime，不跑无必要full regression，不继承1946为fresh结果。

不宣称 SOURCE PASS、transport/BodyStore ADMITTED、WU完成或部署许可；scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/9 UNCLAIMED，server NOT_AUTHORIZED。机器维护架构无需因docs-only证据新增改变runtime map；最终部署前 reconciliation仍待未来精确main/拓扑审查。
