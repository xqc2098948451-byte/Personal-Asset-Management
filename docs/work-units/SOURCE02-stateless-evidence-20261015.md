# SOURCE-02：跨类型对照、法律覆盖矩阵与四码差异

本包为 docs-only 作者证据候选，起点 `ca59ccd04b3fd13f12592145e10bc1a9bd12d182`，分支 `stateless-source02-evidence-20261015`。**SOURCE-02 = NOT_PASS**。完整法律 QDII 集合、固定快照法律 QDII 交集、S&P500／Nasdaq100／合计目标数、完整 required OTC share 数仍均 `UNKNOWN`。本包不授予 production HTTP、adapter 或 transport 准入；独立 exact-SHA 准确性审查待另行完成。

固定范围仍为证监会《公募基金产品索引（截至20260630）》14,170 个精确主码。重新验证原件 SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`，并直接解码原 XLSX 的 `Sheet1` 14,170 条代码／简称，与[逐码覆盖矩阵](SOURCE02-stateless-evidence-20261015-coverage.csv)逐行核对。cutoff `2026-06-30`、issue field `2026-07-19`、web PubDate/generated `2026-08-22 19:47:19` 继续分开，不推时区。

## 同批跨类型查询

复用已经公开暴露并在旧包保存的 EID 净值 UI 查询形状，只变更精确代码及类型，估值日固定为 `2026-06-30`。11 个 GET 均 HTTP200，全部结果数不超过每页20，返回总数、显示数与实际行数相等，故这些精确 query 无缺页。它们并非全市场查询。

| 精确主码 | `all` | `6020-6050` QDII | 详情类别 filter | 法律依据 |
| --- | ---: | ---: | ---: | --- |
| 018475 | 2 | 0 | FOF `6020-6094`：2 | 旧完整中报及合同／境外额度机制 |
| 021044 | 2 | 0 | 股票 `6020-6010`：2 | 旧完整中报及注册 QDII 合同 |
| 025852 | 2 | 0 | 混合 `6020-6040`：2 | 旧完整中报及 QDII 合同／境外额度机制 |
| 018336，正对照 | 2 | 2 | 未另查 | 旧完整 Q2 及截止日身份 |

[对照明细 CSV](SOURCE02-stateless-evidence-20261015-paired-controls.csv)及[机器包](SOURCE02-stateless-evidence-20261015.json)保存精确 URL、请求类型、返回 fund id、原件 hash、UTC 起止时间与行数。前三码在 `all` 与对应类别下，除 `fund.fundType` 外的整行内容逐值一致；`$.aaData[].fund.fundType.code` 分别变成请求中的 `all`／类别码。018336 同样随请求分别返回 `all`／`6020-6050`。

因此，在本次实际对照中，QDII filter 遗漏了已由法律原件确认的 FOF／股票／混合 QDII；行内 type 字段不能作为独立法律分类标签。这加强了旧包的反例，不把零返回记成 `OFFICIAL_NON_QDII_CONFIRMED`。请求按顺序捕获，并非同时或事务快照；不推断服务端实现，也不把几码实验外推成完整跨类型法律分类方法。

## 027379 新法律原件及四码差异

沿旧已保存的精确详情页实际链接取得[生效公告1500810](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1500810)，完整3页、66,255 bytes，SHA256 `ccad05a5b891bd91858c4279baed797eb442ca3618f083e6209791dfc978d3ec`；P1绑定主码027379、A027379／C027380、QDII合同、证监许可[2026]762号、2026-06-02生效。

新取[中报1569668](http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1569668)，完整52页、598,173 bytes，SHA256 `a3ef307f28a97293f0aaa96d4d45cc91cbbdbaab178de5ca23baa6b70eccd62c`。P2明确实际报告期2026-06-02至06-30，P5绑定主码／A-C交易码与生效日，P16复述该 QDII 注册合同及生效日。P1生效公告和中报P2／P5／P16已渲染目视核对。该资料加强历史身份，不是当前官网直销状态或完整交易币种确认。

离线重算保留原集合及精确差集：NAV806行／327 fund id／599 display code，主码 fixed 交集326；Q2目录324条／fixed323；中报目录324条／fixed323。NAV主码−Q2为 `026492,027205,027379`；Q2−中报为 `018336`；中报−Q2为 `027379`；NAV主码−(Q2∪中报)为 `026492,027205`。没有把 observation 数改写为法律全集数。

| 主码 | 已证明事实 | 仍缺少的精确官方证据 |
| --- | --- | --- |
| 018336 | 6月30日仍在运作且有Q2；7月20日最后运作、7月21日清算；不按后续清算从截止日排除 | 为何无中报的实际免编／缺报决定，或该目录覆盖说明 |
| 026492 | 2026-05-27生效；截止日不足两个月，法规允许免编当期定期报告 | 管理人是否实际选择免编、或实际缺报原因 |
| 027205 | 2026-06-24生效；不足两个月且绝非快照后基金 | 管理人是否实际选择免编、或实际缺报原因 |
| 027379 | 新原件确认2026-06-02生效，中报实际覆盖06-02至06-30；允许免编不等于必须免编 | 为何Q2无而中报有的实际决定／目录覆盖说明 |

[差异矩阵](SOURCE02-stateless-evidence-20261015-differences.csv)将四码实际缺报原因均保留为 `UNKNOWN`。相关法规与其他三份完整法律原件复用旧受审包，不重新请求，不把法规可能性提升成某管理人的真实行为原因。

## 14,170 行覆盖矩阵的准确含义

逐码矩阵严格覆盖全部14,170主码，复用旧包的七码跨类型法律事实、四差码法律原件（027379为本轮新增），在 `legal_state_THIS_PACKET_SELECTED_DOCUMENTS_ONLY` 下记录11个 `OFFICIAL_QDII_CONFIRMED`。余14,159行为**本包所选原件尚未审查**的 `QDII_CLASSIFICATION_UNRESOLVED`；这是本包新／复用断言范围，不能撤销旧target、关系、份额或其他法律确认。没有新作非QDII排除。11不是QDII全集数，14,159不是实际全局未决数。

矩阵独立保存旧NAV／Q2／中报查询成员标志、七码法律反例和旧discovery证据引用，不用简称分类，不以 query miss 排除。旧326与七码的333观察并集继续仅是观察集合。target／required-share／manager-current三阶段均标记为本包未执行，避免在法律全集未闭合前输出伪完整目标／份额数。

已受审的四组份额继续按原引用保留：007721=A007721/C007722/D022523；018043=A018043/C018044/D022525；019524=A019524/C019525/I022664；019736=A019736/C019737。既有CNY证据引用继承，不从财报记账单位补币种。513110仍仅为场内目标ETF，不制造A/C/USD兄弟份额。这些是已知向量，不能代替完整required集合。

82行 taxonomy 继续22正面／0 absence／27临时排除／18不适格／15未决，已知关系13/13、管理人40/40。15未决原样为 `003718,003722,012860,012861,012870,012871,016452,016453,017028,017642,019175,021000,160213,161125,161130`。本包 current manager-direct 成功检查数为0，不使用 absence rule，不在 required 尚未确定前重复搜索这些代码。

## 公开指引及访问边界

从旧公开首页 JS 中实际暴露的[指引下载入口](http://eid.csrc.gov.cn/fund/disclose/download_guide_file.do)取得342,091-byte ZIP，SHA256 `eb761cbbaf0b87bae68b0ed92eeb78d6b313f794fa8e5d432ba278d2cb648940`。其中《基金电子披露网站信息披露义务人用户指引》PDF完整5页、2023年5月，解压原字节134,496 bytes、SHA256 `429e6c06ad7c9dce16a41dbc264a02a248e2c38da1205ef9f80e19e42cf2de69`；全5页已提取和渲染核对。

P2区分公共披露网站 `http://eid.csrc.gov.cn/fund` 与信息报送平台，P2-P3说明报送平台需要白名单IP和EKey。全文未给出可覆盖14,170主码的法律QDII分类导出或历史截止日完整性语义。没有访问认证报送平台、填写表格或发送邮件。指引所列HTTP网址不授予 production HTTP安全例外，也不证明自动化或再分发许可。

针对027379的管理人官网搜索返回一份精确历史申赎公告线索；本地一次guarded取证在DNS检查报告 `NON_PUBLIC_DNS` 后、HTTP连接／请求写入前拒绝。失败分支未保存具体DNS地址，故只能复核guard类别与拒绝位置，不能独立重建具体触发地址；没有status、body或hash，未重试或改DNS／代理。搜索文本只作线索，不把它升级为法律原件、当前申购可用或官网成功检查。

全部新增本地成功响应均为独立公开EID HTTP GET：14次成功；另1次管理人DNS阶段拒绝；无只读POST、无真实quote POST。单进程串行，同host end→start至少5秒；精确账见JSON。HTTP raw/hash保存观察内容，不能证明TLS认证来源；production HTTP保持未授权。未关闭TLS校验、跟随降级、登录或绕过访问控制。两次web工具／四条查询的完整返回另存 `WEB_TOOL_TEXT_ONLY`，其hash不是官方原始字节hash；工具内部请求／peer／重试／间隔不可观察，不计入本地间隔声明。首批搜索索引返回的无关第三方结果未作为数据源或另行抓取。

## 验证与下一最小输入

外部目录 `D:\Asset Manage\stateless-source-evidence-20261015\source02` 保存本波全部raw／receipt／脚本／提取页／9张关键页渲染／web返回。`build-package.py`验证14份完整响应hash及大小、固定XLSX独立解码、14,170行唯一性、11条对照、四码差集、027379实际详情链接绑定、11份选定法律原件hash，以及66个冻结正文逐blob。backend tree仍为 `ccccfc77c8c7a7dc78e59707830e12bdd15d677d`。

下一缺口是覆盖全部固定主码、跨股票／混合／FOF等类别的官方代码级法律QDII分类导出，或有权威完整覆盖语义的可重复方法，并明确2026-06-30适用期、主码／份额码绑定、终止合并更名、无净值／非日频净值、定期报告豁免和完整分页。不能用filter、单日NAV、报告有无、名称／benchmark或342汇总减法代替。没有证据证明这种公开导出不存在；本包也未取得它。停止扩展相同无完整性语义的查询路径。

提交前复核JSON／CSV、输入／输出hash、`git diff --check`与改动范围。仅新增本组三个CSV及MD／JSON，不改旧受审文件、frozen、runtime、manifest或DEVELOPMENT_STATUS，不触碰任何历史STOP根。docs-only未跑fresh backend full，也不继承历史1946为本波测试结果。SOURCE02/05保持NOT_PASS，WU014/016未实施，scheduler/cleanup DISABLED，Release/Deployment NOT_PASSED，Gate8/9 UNCLAIMED，server NOT_AUTHORIZED。
