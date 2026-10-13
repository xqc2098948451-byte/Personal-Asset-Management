# SOURCE-05 — 来源角色生效与剩余语义缺口

Date: `2026-10-13`（Asia/Shanghai）。本批只追加离线语义核查及一个缺口文档访问记录，未新发 ChinaBond POST。Architecture V7 / ACR-006 角色发布后，ChinaBond 是农行报价主候选，ABC 官网安全可访问时 fallback/cross-check；Plan 对齐另经 IPCR-003。状态仍 `SOURCE-05 NOT_VALIDATED / NO PRODUCTION ADAPTER`。

## 现有逐字段证据

既有 ACR-004 安全投影及 metadata 在 `D:/Asset Manage/Personal-Asset-Management/.venv/chinabond-assessment-acr004-20261013/real-post-acr004-phase01/`，git执行 SHA `8148f195a1a1f3bf273abd58d6a9fbbac114d8eb`。报价 body hash `b3b4c1f44eba6415a29203dcc8e0f0e517f5414b66a0790923f1cfbf2608df49`；projection hash `9900714e105a971adc92df50d45688e9e0558436eed2d7015abd399ea9631b1c`，fetched `2026-10-13T09:46:11.625701Z`。元数据 source=NOT_VALIDATED，body未保留。六券旧错误selector的负证据不覆盖，当前正确第六券为2604103。

| 验证维度 | 已有证据 | 剩余缺口 |
| --- | --- | --- |
| 农行机构 | 官方页 selector 0002；更正后六匹配券逐行 traderNameAbbr 安全投影 ABC_MATCH，包括2604103 | 生产机构契约仍须精确审查，不能仅凭 provider身份或候选投影代替生产准入 |
| 投资者方向 | 官方渲染路径 investor buy→sellDirtyPrice，investor sell→buyDirtyPrice，表头为全价 | 不凭字段名猜侧；adapter按实际源行/单位合同验证后才可发布 |
| full-price | 页面双侧全价标签与DirtyPrice字段 | 数值净/全价转换及应计息不得重复；标签不证明价格分母 |
| 价格分母/face unit/币种 | 合同面值或其他估值表单位是不同事实 | ChinaBond该报价接口每百面值分母/币种未证实，不能移植100元合同面值/中债估值单位 |
| source business time | 六券curTimeStr严格time-only值，类型TIME_ONLY_UNZONED | 无可验证行日期/时区，quotationDate仅UI/query参数；无官方semantics证明各返回行业务日期绑定，未建立绑定，lag NOT_EVALUATED / 不造FRESH |
| 真实周期/休市 | 三个历史采样的报价body hash相同 | 不能称不同正常报价周期；周末/休市与稳定性未完成 |
| 全11字段 | 字段schema可得性与部分候选分开记录 | name/type/date等有PRESENT_UNPROJECTED；bank official buy/sell YTM未由投影证明，不能拿calculated/provider yield补官方字段 |
| source use | UDR-005 有界用户风险接受 | terms仍UNRESOLVED，绝非明确grant；具体禁止必须override并停止收集 |

ACR-004 既有228行候选派生表为63 AVAILABLE_NOT_YET_VALIDATED /165 MISSING，accepted quote事实与contract revisions均0；这些不同角色计数不能转成 SOURCE-05 完整度。2604103在该更正后投影中同时有detail及报价候选；报价行 `$.cashBondList[202]` 保留 `buyDirtyPrice=99.37`、`sellDirtyPrice=99.43`、`ABC_MATCH` 和 `curTimeStr=15:20:35 / TIME_ONLY_UNZONED`。它们不证明价格分母/币种、完整业务时间或生产准入。此前错误selector2604106的五券投影/空detail是另一历史阶段，不混用。

## 单一针对性官方规则缺口

对既有 MD-05 直接链接的农行2026-02-02更新业务规则公告及其附件进行官方链接发现，识别 `https://www.abchina.com/cn/PersonalServices/SvcBulletin/202602/W020260202599391741745.pdf`（2026-1业务规则）。web检索/读取仅作发现，不导入SOURCE accepted evidence；未把中债估值页面或银行其他业务文件的单位移植为本ChinaBond quote合同。

只对上述新精确附件尝试一次未修改PublicHTTP GET，公网DNS检查失败，在HTTP前拒绝：`Source DNS is not wholly public`。没有response/status/body，不重试、不绕安全边界。完整失败记录 `D:/Asset Manage/continuation-evidence/source05-semantics-batch-20261013/request.json`；原 helper 不注册业务source、无金融登录。本地无法保全此附件的官方原文，故其 bank-level pricing/currency规则只能保留候选，且即使取得也须独立证明与ChinaBond接口字段的绑定及版本适用性。

ABC legacy TLS和本机Fake-IP边界继续封闭，未重放原失败报价入口。未来生产POST/retained-evidence合同仍需独立 review/必要ACR；本批不运行production adapter/scheduler。SOURCE-06从实际券的公开合同事实组合，不承担上述quote timestamp补值职责；五类别规则不缩窄。SOURCE/Gate、生产清理和部署状态不变。
