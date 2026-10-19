# SOURCE02 field-scoped source assessment — independent accuracy review

**ASSESSMENT ACCURACY PASS — 0 remaining material findings。** 此结论仅确认评估、来源字段映射和保留证据准确；**SOURCE02仍为NOT_PASS，WU014 runtime未实施。**

- Candidate commit: `98af5b2c9aecf1a859d798d864daa2c29ce27204`
- Review-input manifest SHA256: `0d100a9faae4d57a82cec6aa58d084966afed01b6aea733bce5df19ae7555c31`
- Base: `fa92fb86ef4f20972637ca8159ab108776232fb0`；origin/main: `f8755c497314995171a86ea1c009ebcef819b83c`。
- 31个核心输入hash全部匹配；35个seal artifact与工作字节及candidate Git blob一致。离线verifier exit 0；仅截获其固定report写入，输出与现存report字节一致，未改核心。

评估为9/9字段组有正式来源，但79份额×9字段仅695/711单元覆盖、68/79份额完整。16个真实缺口：广发5份额的状态及限额共10项、国泰017030直销1项、华泰柏瑞3份额限额、宝盈2份额限额。registry共359项，其中FORMAL_V1为313项。

## 原实质发现及修复

- **R1 / RESOLVED**：建信纯公告目录被提升为独立PURCHASE_LIMIT/PURCHASE_STATUS，复制frozen金额却没有正文金额字段。 `S02F-0A7F4EF577AF4C0E-PURCHASE_LIMIT`。目录变为FIELD_NOT_PRESENT/supporting；实际金额公告正文保留，新增机械负断言。
- **R2 / RESOLVED**：华安040047纯exact identity页面被提升为独立DIRECT_SALES_ELIGIBILITY，实际资格限制来自法律正文。 `S02F-08D668FE4E72F18E-DIRECT_SALES_ELIGIBILITY`。身份佐证变为FIELD_NOT_PRESENT；资格由具有实际字段的法律正文承担。同根因目录/UI/个人或币种定义辅助证据系统降级。

系统修复后重新审查；未隐藏原发现。GF/JS新增有限法律正文recipe、CIFM显式复合recipe仅恢复实际有字段且有自动receipt的范围。缺失来源导致的coverage不会以冻结业务值填补。

## 15项独立审查

| # | 检查 | 结论与验证证据 |
| --- | --- | --- |
| SR01 | 官方来源身份 | PASS — 来源URL逐项对照继承的官方host inventory；EID/CSRC、管理人官网及官方静态/API范围内，无第三方业务来源。GF/JS同时标注管理人document_author与EID发布host。 证据：`SOURCE02-CURRENT-USE-ADMISSION-20261018-source-inventory.json`、`SOURCE02-FORMAL-FIELD-SOURCE-REGISTRY-20261018.json` |
| SR02 | 当前自动取得真实成功 | PASS — 最终860个FORMAL观察对应110份unique raw；827个HTTP观察逐项反查12份原JSONL/CSV/R5 embedded receipt，URL/request/hash均匹配。原始HTTP字段未保留时保持unknown；失败HTTP/PDF和空字段不准入。 证据：`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-observations.json`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-request-manifest.jsonl` |
| SR03 | 无金融登录 | PASS — 本轮HTTP与浏览器记录financial_login=false，公开产品/披露/销售栏目recipe未点击申购或登录；没有金融账户、账户cookie/token/OTP要求。 证据：`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-fetch.py`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-browser-observations.json` |
| SR04 | 无安全绕过 | PASS — 5次HTTP均verify=True、trust_env=False、redirects/retries=0；公开DNS/peer校验及普通浏览器路径，无direct-IP/hosts/resolve、CAPTCHA/WAF绕过或TLS弱化。旧receipt未暴露字段不补造。 证据：`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-fetch.py`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-current-fetch.jsonl` |
| SR05 | 公开动态recipe | PASS — 国泰017028/160213精确页面销售机构DOM有直销表，017030栏目空而保留缺口。万家公开fundState请求与精确产品script绑定；响应fundcode为空，只作完整组合链的佐证。 证据：`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-browser-observations.json`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-observations.json` |
| SR06 | 目标字段实际取得 | PASS — 目录、身份/币种佐证和UI语义映射降为supporting，不能独立提供状态、直销或金额。GF五份额的EID正文只证明个人网上直销结构资格；统一页购买/定投按钮不证明状态。JS按物理7/42/43/81页独立短条款验证，最低额不当当前cap。 证据：`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-build.py`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-verify.py`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-observations.json` |
| SR07 | exact-share绑定 | PASS — 逐source+field的formal_exact_codes重建79×9矩阵与711行role map；仅实际formal子集贡献覆盖。695个单元、68份额完整，16缺口是反集，无同host/parent/sibling整体验证晋升。 证据：`SOURCE02-FORMAL-PRODUCTION-ROLE-MAP-20261018.csv`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-exact-scope.csv`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-blockers.csv` |
| SR08 | 字段语义 | PASS — 资格与当前状态分开；全面暂停仅派生NOT_APPLICABLE限额，不造数值。万家保留精确产品+公开XHR+direct DOM+有效限额PDF链；CIFM保留当前正限额正文+exact direct+目录版本检查7项依赖，旧300/30不作当前cap。 证据：`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-observations.json`、`SOURCE02-FORMAL-FIELD-SOURCE-REGISTRY-20261018.json` |
| SR09 | 日期与单位 | PASS — source effective/business date、retrieved_at、publication/NAV日期及unknown分开。万家为直销A/C合并每日每账户LT100CNY，代销LT10不借用；CIFM10CNY/1USD与7月27日生效分开。未声称已重新验证holiday日历或某日可下单。 证据：`SOURCE02-FORMAL-FIELD-SOURCE-REGISTRY-20261018.json`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-observations.json` |
| SR10 | field-scoped registry与provenance | PASS — 359 entries、313 FORMAL_V1；source_id+field+exact scope+recipe/version以及source-independent normalized contract可追踪。旧AX仅2观察明确CRLF→LF文本转换，HTTP body不转换。raw/text双hash核验；Word97 C0055/A0038只读CFB/FIB/PlcPcd重提取逐字节一致。Owner-only观察0个FORMAL，冻结Owner provenance保留。 证据：`SOURCE02-FORMAL-FIELD-SOURCE-REGISTRY-20261018.json`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-observations.json`、`FUND-CURRENT-DIRECT-SALES-PHASEB-R2-20261017-doc-extract.py` |
| SR11 | 一般条款不作硬阻断 | PASS — 存在UNRESOLVED_GENERAL_TERMS与FORMAL_V1并存的实际entries；explicit permission/licence不是前置，未知条款没有自动触发NOT_PASS。 证据：`SOURCE-FIELD-FORMAL-ADMISSION-OWNER-POLICY-20261018.json`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-build.py` |
| SR12 | 明确当前禁止fail closed | PASS — build优先处理explicit_prohibition_found==YES；FORMAL分支与verifier均拒明确禁止。当前explicit prohibition计数0，不将其解释为明示许可。 证据：`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-build.py`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-verify.py` |
| SR13 | 无频率/长期证明前置 | PASS — Owner附录明确不要求固定频率、长期稳定、scheduler或licence证明；本轮5次HTTP单次尝试、7次浏览器顶层导航，无多周期稳定性试验，child requests未知。 证据：`SOURCE-FIELD-FORMAL-ADMISSION-OWNER-POLICY-20261018.md`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-request-manifest.jsonl` |
| SR14 | 79条冻结业务不变 | PASS — 冻结CSV SHA256=aae3b4499eb0a8974e01d6fcb004211e41400b50e44fcaaa5f3a02f0599e63b6；23 parents/79 shares/29 available/48 temporary/2 ineligible/0 unresolved守恒。BCR003/MD09/IPCR010/WORK_UNITS、backend与.gpt-codex相对base无变更；Owner addendum足以解释field准入，无新WU。 证据：`FUND-CURRENT-DIRECT-SALES-FINAL-20261018-results.csv`、`FUND-CURRENT-DIRECT-SALES-BUSINESS-FREEZE-20261018.json`、`SOURCE-FIELD-FORMAL-ADMISSION-OWNER-POLICY-20261018.md` |
| SR15 | NAV不进入SOURCE02 | PASS — required field groups恰为9，无UNIT_NAV；SOURCE01未改，29可用中的23 CNY required、6 USD not required、0 gaps继承。缺口使SOURCE02 NOT_PASS，WU014 runtime/targeted/code review/full backend均NOT_RUN，不要求无条件runtime。 证据：`SOURCE-FIELD-FORMAL-ADMISSION-OWNER-POLICY-20261018.json`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018.json`、`SOURCE02-FORMAL-FIELD-ADMISSION-20261018-verification.json` |

## 限制与停止边界

- Review was offline and reuses recent accepted official automated evidence; it does not claim new live fetches by the reviewer.
- Legacy embedded HTTP receipts omit some DNS/TCP/TLS or authentication flags; omitted metadata remains unknown rather than invented. Browser HTTP status/DNS/TLS/child request counts are also unknown where not exposed.
- CIFM R2E0012/R2E0020 state that a pinned annual holiday notice was checked separately, but its underlying body/receipt was not retained. This review does not revalidate holiday dates, day-specific orderability, or alter frozen CURRENTLY_AVAILABLE classifications.
- Owner adjudication and original screenshot provenance remain in frozen inputs; newly available automated official recipes do not rewrite that history.
- SOURCE02 remains NOT_PASS. WU014 runtime implementation, runtime tests, code review and full backend were not run; WU016/WU020/scheduler/cleanup were not started.

Owner policy附录可以解释现有BCR003/MD09/IPCR010/WU014的当前安全获取、可验证provenance与adapter/fail-safe合同，不需改冻结正文。SOURCE01、NAV范围和79条业务事实均未变；没有新正式WU。

本review未提交、push、merge或访问网络；仅新增本MD与同名JSON。
