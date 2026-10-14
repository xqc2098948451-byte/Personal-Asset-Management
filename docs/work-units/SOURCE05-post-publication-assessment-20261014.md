# SOURCE-05：最小变更发布及后续真实评估

用户2026-10-14批准已落实：Architecture V8 / ACR-007、Implementation Plan V5 / IPCR-004均已fresh独立审查零实质问题、单独freeze/publication及普通main集成。发布时main/remote：`5fc18be3f695e547c673d11ee637454045587cc3`。本次只改变docs；backend tree `b98b44f2904151f0aee7996c995145a5fd7147e9`不变，原1740 PASS只绑定这棵相同tree，没有重跑或声称新runtime测试。

| 变更 | Work | Publication | 独立回执 SHA256 |
| --- | --- | --- | --- |
| ACR-007 / Architecture V8 | `566b0845edf33ca64da5071ce9ce447a755aa8e0` | `e0bc6c2c0a486bb3a41a1207f63d152edbdd5581` | `a9fb51c08b4fd88c28eca45659ff66d4574ab07071284757eb7045a6e0778e9e` |
| IPCR-004 / Plan V5 | `7fc1379fe44c57437c570b682fc043bc5d4e65c6` | `106d326c3c7ba0596033fda6e9f6c59f48c24205` | `f1b62c28439dbb4ceedf321a09951fa2c837893532f4c9dbb874302729d1b0a0` |

ACR独立131项、IPCR独立697项检查；44WU/73primary/100DAG与43其他WU正文不变。Publication仅写manifest/DEVELOPMENT_STATUS，受审正文未改。Product6+Architecture30+Plan12共48冻结body逐个匹配。发布seal `D:/Asset Manage/continuation-evidence/source05-governance-publication-seal-20261014.json` SHA256 `7e5709b7826fc64fca6c222756bdee88608b103ff70301203862d6bfde1b3f9c`。

批准仅建立有条件固定农行0002 quote POST/完整原件边界。具体response schema/无敏感验证器和production transport未获准；旧手工六券closed projection规则保持原scope。SOURCE-05仍NOT_PASS，WU-017未实施；不需重复批准本次同一范围。

## 新真实读取与原件边界

在发布后当前主线执行一次新手工phase：公开页面GET一次、共享host完成后间隔≥5秒、固定quote POST一次、detail POST零次，无retry。GET实际200/36666B，SHA256 `45067cf0a994918662e315c5ec894e396a7b02cfe0f45ae6b3d87af9b402d2f6`，与旧页面一致。

POST requested quotationDate=2026-10-14 / traderCode0002，started `2026-10-14T05:14:52.139012+00:00`、completed `2026-10-14T05:14:52.799088+00:00`（原始UTC记录）。实际200/application/json、282912完整identity wire bytes，response SHA256 `d0805f6c7f4c3d21f8e0928ff9f908ac090aea35185babab1b0a8a442437faf4`。**body NOT_RETAINED**；完整接收后计算完整hash是metadata，不表示存有可replay原件或获准完整schema。安全projection SHA256 `4010cb9a5afd62861aaef194ff6d31b065e1066e21be79899240707eb3663622`。metadata的 `schema_valid / SCHEMA_VALID_ONLY` 仅为既有手工结构及投影校验，不是ACR007精确完整schema/no-sensitive准入。

仅六个validation向量的安全投影（以下均非accepted生产报价、单位/币种未准入）：

| code | investor buy字段sellDirtyPrice | investor sell字段buyDirtyPrice | curTimeStr / classification |
| --- | --- | --- | --- |
| 230407 | 102.93 | 102.87 | 10:04:25 / TIME_ONLY_UNZONED |
| 250220 | 101.57 | 101.31 | 10:04:25 / TIME_ONLY_UNZONED |
| 250420 | 101.53 | 101.27 | 10:04:25 / TIME_ONLY_UNZONED |
| 260016 | 100.47 | 100.19 | 10:04:25 / TIME_ONLY_UNZONED |
| 2604103 | 99.44 | 99.38 | 10:04:25 / TIME_ONLY_UNZONED |
| 269953 | 99.60 | 99.54 | 10:04:25 / TIME_ONLY_UNZONED |

与2026-10-13T09:46:11.625701Z真实旧样本（body hash `b3b4c1f44eba6415a29203dcc8e0f0e517f5414b66a0790923f1cfbf2608df49`）相比，本次response hash及去除fetch/path/hash/time后六券业务投影hash均改变。规范化业务hash旧 `74da4e91c9c3ed4ca5dc6ca07a381fe43dc7b54b19136af3d0ca16505d8967b4` → 新 `b4dc891683397c9b772ab45df7e8170361bc9d362e7c6a0de40561e1d574a3d7`；保留重复分支/来源组，不因array index移动或抓取时刻制造业务变化。

这只证明两个实际抓取窗口不同且返回业务候选改变；不能因requested日期、UI标题或hash改变，宣称每返回行业务日期已绑定或两个真正正常publication cycles已验收。今天time-only10:04:25仍无来源日期/zone，不能用fetched_at或主机时区补齐，freshness/lag NOT_EVALUATED。当前没有source schema、accepted quotes、完整计算输入、QuantLib调用或用户持仓创建。

## 仍必需的来源证据

| Required criterion | 精确当前结果 / 阻断项 |
| --- | --- |
| S05-R01 / 固定农行机构及provider角色 | PARTIAL_MANUAL_EVIDENCE；Generic production exact per-row schema/institution admission still absent |
| S05-R02 / 投资者双侧/full-price | MANUAL_RENDERING_EVIDENCE_ONLY；Not an accepted production quote until unit/currency/date/schema gates close |
| S05-R03 / price denominator/per100 | NOT_CLOSED；Official interface-specific denominator binding missing; no convention inference |
| S05-R04 / quote currency | NOT_CLOSED；元/face100 and bond category cannot establish quote CNY |
| S05-R05 / quotationDate to every returned row business date | NOT_CLOSED；Query/UI/changed bytes do not independently prove every row business date |
| S05-R06 / curTimeStr semantics/timezone | TIME_ONLY_UNZONED；No source timezone/date binding; no exact lag/FRESH |
| S05-R07 / no-quote/suspended | PARTIAL_UI_ONLY；UI empty result is not suspended/no-quote business-state proof; no genuine such sample |
| S05-R08 / multiple genuine normal publication cycles | OBSERVATIONS_CHANGED_CYCLES_NOT_VALIDATED；Source business-date/time binding and normal calendar still missing; no new-cycle claim |
| S05-R09 / holiday/non-trading behavior | NOT_CLOSED；Do not infer holiday state from empty list/clock/calendar custom |
| S05-R10 / 完整生产schema/无敏感验证器 | NOT_ADMITTED；Exact closed response schema, explicit no-sensitive proof and validator independent review required before body retention |
| S05-R11 / 具体生产transport安全准入 | CONDITIONAL_BOUNDARY_PUBLISHED_NO_IMPLEMENTATION；Precise implementation/actual connection and DNS-change review still required; no production client admitted |
| S05-G01 / 治理边界及原件保护 | PUBLISHED_CONTRACT_ONLY；Not SOURCE05 or schema/adapter PASS |

当前页面buildXQMM的空list分支明确显示无符合条件数据，但它也可表示筛选无匹配，不能等同暂停报价或holiday。实际empty/suspended/non-trading及来源calendar仍无可接受证据。当前页面与UI日期只是请求/展示语义，不是服务端逐行日期合同。

官方搜索新发现[农行269953分销公告](https://ewealth.abchina.com/bond/knowinfo/FundBulletin/202608/t20260826_2658477.htm)提供该同券每份100元面额、元/份全价的银行分销口径；这是PRIMARY_WEB_DISCOVERY_ONLY，未本地保全/准入，更不能移植为ChinaBond二级双边quote字段分母或币种。2026-1规则PDF仍未取得可保全原文；web发现/超时不替代raw，未重试本地已封闭ABC DNS/TLS路径或弱化安全。对ChinaBond域的精确接口/单位/date查询未取得额外官方契约，不把搜索空结果当不存在的证明。

下一步仍是在同一已批准范围内取得interface-specific分母/币种/逐行日期与时间、no-quote/holiday、真正normal cycles及精确schema/no-sensitive证据。没有这些不能准备SOURCE-05 PASS或实现WU-017；没有新增权限请求，也不重新讨论UDR005一般许可。其他已闭合SOURCE/WU不变；WU014仍缺SOURCE02完整性，WU016/020前置未齐。

实际证据：`D:/Asset Manage/continuation-evidence/source05-after-publication-20261014/assessment.json` SHA256 `a095b09a3cb303acb09fc82e918de72abe5bd021a5b023e35a810d54e5896865`；逐项machine-readable矩阵：[SOURCE05-post-publication-criteria-20261014.json](SOURCE05-post-publication-criteria-20261014.json)。scheduler/cleanup DISABLED，Release/Deployment/Gate8/Gate9/server access未声称。
