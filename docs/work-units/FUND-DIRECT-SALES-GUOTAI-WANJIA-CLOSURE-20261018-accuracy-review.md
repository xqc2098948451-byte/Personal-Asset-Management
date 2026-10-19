# Fresh Independent Accuracy Review — 第二轮

结论：**PASS**，open findings = **0**。AR-001 已修正。第二轮冻结 SHA256：`99c66ee589d39d561a1cdcc6459b3abc54098a1eda480ca5b7de9e77816e6cf0`，54 文件全部匹配。首轮 CHANGES_REQUIRED 报告和冻结清单按原字节保留。

14 条证据现在使用 `observed_value` 和逐条 `observation_semantics`：Owner 组合观察3条、解码JSON字段2条、非连续官方节选5条、渲染字段组合2条、分析者组合推断2条。万家 current-positive 两条明确标为 `ANALYST_COMBINED_CHAIN_INFERENCE`。文本值、raw path/hash和supporting refs全部未变，反向恢复字段后，整个主JSON与首轮输入相同，原evidence canonical hash恰为 `2114f4d64d09c3f0e5f5aeb2c33f036ac4e35e2abdd3de77365c063a175fc735`。JSON/CSV和生成器一致。

独立在内存中还原并核对首轮证据hash后，新verifier如预期在 AR-001 断言失败；修正后的完整verify PASS，locator 5 tests OK。网络审计与普通写保护开启，两处write_bytes拟写内容均与现有冻结文件完全相同，跳过写入。未执行collector、未新增DNS/HTTP/browser/search或账户动作。

业务结论保持：万家019441/019442为 `CURRENTLY_AVAILABLE / LIMITED_OPEN`，直销严格 `<100 CNY`，不含100、A/C合并、单日、单基金账户、多笔累计及申购含定投全部保留；代销 `<10 CNY` 独立。exact页面的A/C法定名称及直销tab加原始公告形成有效组合证据。XHR回显code为空，不能独立证明exact状态。

国泰三条只有自营直销资格按用户授权Owner观察admission为PROVEN；缺截图原字节和原时刻已诚实披露。当前申购/当前限额仍UNRESOLVED。节假日恢复公告保留其他限制，目录检查不完整；160213历史100/100和NAV日期未冒认为当前交易证据。因此本review PASS不表示五条全部当前可购，SOURCE02仍NOT_PASS。

独立再次复算：79唯一code，`22 AVAILABLE / 28 TEMPORARY / 2 INELIGIBLE / 27 UNRESOLVED`；其他74对象完全继承R3，含24技术阻断share。matrix1408仅15变更、1393保护；gap2435仅15变更、2420保护；eligible22，SOURCE01共6 contract、exact覆盖3、needNAV19。业务79行、矩阵/gap、eligible/NAV、主MD和全部原件均与首轮相同。SOURCE01工作树基线SHA不变，与R3/base的git原件仅CRLF/LF差异，JSON值一致。

本轮来源取得统计仍为collector8 HTTP（7GET+1公开只读CMS POST）、8预检拒绝、浏览器2次顶层导航。自动子资源数未暴露，未混成总请求数。

§26全部15项逐项核对如下；PASS表示准确性与边界通过，国泰current缺口仍明确保留。

| 项 | 结论 | 核对说明 |
|---|---|---|
| 1 | PASS | 五条 scope：目标和实际变更对象均为017028/017030/160213/019441/019442；collector所有share_codes均为其子集。 |
| 2 | PASS | 其余74条未改：按share_code及原顺序逐对象对照R3，74条完全相同；其中24条access share无新请求。 |
| 3 | PASS | 万家exact binding：019441/A及019442/C各自overview具有exact code、法定名称；sales AX保留各自标题/code与网上直销平台、万家基金直销中心。PDF虽以019441标识基金，但明文涵盖A类和C类，两类绑定闭合。 |
| 4 | PASS | 万家严格100元及全部scope：从原PDF独立pypdf提取并视觉检查，直销<100CNY、不含100、A/C合并、单日、单基金账户、单笔或多笔累计、申购含定投均保留；代销<10CNY另列。 |
| 5 | PASS | 国泰自营直销：仅依据用户§4明确提供并授权admission的三张exact-page观察，均列电子交易平台及直销柜台。承认是Owner陈述的渲染观察，未独立看到截图原字节。 |
| 6 | PASS | Owner provenance：source_type/evidence_acquisition为OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE，authority为OWNER_EVIDENCE_ADMISSION；captured_at为null，原截图/原时刻未提供有明文说明，未伪装本轮HTTPfetch。观察内容已改observed_value并明确OWNER_REPORTED_COMPOSITE_OBSERVATION；AR-001已复核修正。 |
| 7 | PASS | 017028/017030 current状态保守：2026-09-02原PDF确列两条，9/8仅恢复节假日暂停且保留其他限制；www目录忽略query，真实e域名查询被预检拒绝。因此current status保留UNRESOLVED，没有仅凭2024旧公告或不完整目录升级。 |
| 8 | PASS | 160213 current100元未冒认：本轮无法复核current official page/交易时间；旧HTML确有buy.high/accumulation100及NAV日期2026-10-14T16:00:00.000Z，但current purchase_limit_amount=null、current status UNRESOLVED；100仅存last_saved字段。原要求的当前100元事实仍未证成，准确披露此缺口。 |
| 9 | PASS | 无按钮颜色推断：未把灰色按钮当暂停，也未把balance=1000、NAV日或未经解释GT boolean当current状态/限额；WJ状态用exact页面+明文正向公告组合。 |
| 10 | PASS | 确定性locator：五个code各自直接生成指定官方URL；国泰route大小写等价但不同host不等价；malformed/out-of-scope输入被拒绝。独立运行5 tests OK，SEARCH_ENGINE_REQUIRED=NO。 |
| 11 | PASS | 动态失败不等于NO_EVIDENCE：helper区分五种规定状态；WJ实际留存rendered DOM、脚本及publicXHR，GT记录blocked并分析保留embeddedJSON，无把缺静态字段判作不存在。 |
| 12 | PASS | fake-IP/SSRF边界：collector源码含standard getaddrinfo global-address preflight及public-peer校验；8拒绝均无HTTP，含Owner重访GW0013-15；8实际HTTP仅官方host，0redirect/登录/transaction。审查未执行采集器、未发起网络。原6host诊断文件SHA未变。 |
| 13 | PASS | 79行守恒：独立按原R3映射、JSON及94列完整CSV逐行对照，唯一code79；22+28+2+27=79，UNRESOLVED减少2。 |
| 14 | PASS | eligible/NAV重新派生：eligible完整22行等于最终results筛选且逐字段相同；NAV22行顺序/metadata/exact contract join正确。SOURCE01六contract，覆盖016452/017641/019172三条，needNAV19；未新增adapter。 |
| 15 | PASS | SOURCE02继续NOT_PASS：JSON/MD及matrix summary均为NOT_PASS；保留国泰current缺口、24access问题及NAV/production admission边界。 |

仅可按冻结白名单完成摘要状态、finalization audit与最终SHA；不得借本PASS改变当前业务结论。详细实算哈希、证据引用和修正验证记录见同前缀accuracy-review.json。
