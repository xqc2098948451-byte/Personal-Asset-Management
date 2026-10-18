# Fresh Independent Accuracy Review — 首轮

结论：**CHANGES_REQUIRED**。冻结输入 SHA256：`9f4e458264a36351a582e309b1c4732b1d1e0c3f60d817af58f58a2962eee0a1`，50 个文件哈希全部一致。独立复算支持本轮业务结论；需先修正 AR-001 的证据语义标注。

- **AR-001 / P2：区分观察、解析值与逐字引文。** `evidence.quote` 混用了组合字段观察、非连续公告节选、JSON 解码后重序列化内容和分析者组合推断。尤其 JSON 第 9032 / 9101 行的 WJ current-positive “LIMITED_OPEN supported by …”未出现在 HTTP 原件，不能呈现为官方逐字引文。应改为 `observed_value` 并逐条增加 `observation_semantics`，保留原件哈希、supporting refs，更新生成器/CSV、增加语义检查后重冻。此发现不要求改变业务79行或原始证据。

万家 019441/A、019442/C 的 exact code、法定名称和自营直销 tab 由本轮 AX 记录绑定，原始 2026-09-28 PDF 明确同时涵盖 A/C，两者共同支持 `CURRENTLY_AVAILABLE / LIMITED_OPEN`。直销必须严格 `<100 CNY`，A/C 合并、单日、单基金账户、单笔或多笔累计、申购含定投均准确保存；代销 `<10 CNY` 独立。XHR 回显 code 为空、两次响应相同，不能独立证明 exact status；本复核未以其单独闭合。

国泰三条的 `PROVEN` 只表示用户明确授权的 Owner 自营直销观察 admission。没有截图原字节/原始观察时间，已以 null/context 诚实披露。2026-09-02 原 PDF 只是节假日恢复且保留其他限制，真实公告 form 查询与 exact current 页面均被地址预检阻断，故三条 current purchase / current limit 保持 `UNRESOLVED` 合理。160213 旧页 100/100 及 NAV 时间仅作历史上下文，原要求的“当前100元限额”仍未证成。

独立重算：79条唯一code，`22 AVAILABLE / 28 TEMPORARY / 2 INELIGIBLE / 27 UNRESOLVED`，unresolved减少2。仅五目标对象变更，其他74对象完全继承R3，含24 access share无本轮请求。matrix共1408，精确15条变更、1393条保护；gap共2435，精确15条变更、2420条保护。eligible 22，SOURCE01共6 contract，exact覆盖3（016452/017641/019172），need NAV 19。SOURCE01工作树基线哈希一致，与git blob仅CRLF/LF差异，JSON语义相同。SOURCE02仍 `NOT_PASS`。

已实跑 locator 5 tests：OK；离线 verify：PASS。验证时审计禁止网络/普通写入，并拦截两处 write_bytes：拟写 bytes 与已有冻结文件完全相同，均跳过，实际验证写入0。另独立对照R3/git、重算JSON/CSV及joins，核50冻结文件、14个source输入与106项上游manifest哈希；原PDF独立提取，并完整视觉检查3张相关页。未执行collector，未新增DNS/HTTP/browser/search，也未使用真实账号。

本轮 collector 实际8 HTTP（7 GET+1公开只读CMS POST），8预检拒绝，浏览器2次顶层产品导航；自动子资源数未暴露，未把8误报为全量网络请求。

§26逐项检查（PASS是准确性检查，不表示国泰current缺口已闭合）：

| 项 | 结论 | 核对证据与边界 |
|---|---|---|
| 1 | PASS | 五条 scope：目标和实际变更对象均为017028/017030/160213/019441/019442；collector所有share_codes均为其子集。 |
| 2 | PASS | 其余74条未改：按share_code及原顺序逐对象对照R3，74条完全相同；其中24条access share无新请求。 |
| 3 | PASS | 万家exact binding：019441/A及019442/C各自overview具有exact code、法定名称；sales AX保留各自标题/code与网上直销平台、万家基金直销中心。PDF虽以019441标识基金，但明文涵盖A类和C类，两类绑定闭合。 |
| 4 | PASS | 万家严格100元及全部scope：从原PDF独立pypdf提取并视觉检查，直销<100CNY、不含100、A/C合并、单日、单基金账户、单笔或多笔累计、申购含定投均保留；代销<10CNY另列。 |
| 5 | PASS | 国泰自营直销：仅依据用户§4明确提供并授权admission的三张exact-page观察，均列电子交易平台及直销柜台。承认是Owner陈述的渲染观察，未独立看到截图原字节。 |
| 6 | PASS | Owner provenance：source_type/evidence_acquisition为OWNER_PROVIDED_RENDERED_OFFICIAL_PAGE，authority为OWNER_EVIDENCE_ADMISSION；captured_at为null，原截图/原时刻未提供有明文说明，未伪装本轮HTTPfetch。证据观察/引文语义另见AR-001。 |
| 7 | PASS | 017028/017030 current状态保守：2026-09-02原PDF确列两条，9/8仅恢复节假日暂停且保留其他限制；www目录忽略query，真实e域名查询被预检拒绝。因此current status保留UNRESOLVED，没有仅凭2024旧公告或不完整目录升级。 |
| 8 | PASS | 160213 current100元未冒认：本轮无法复核current official page/交易时间；旧HTML确有buy.high/accumulation100及NAV日期2026-10-14T16:00:00.000Z，但current purchase_limit_amount=null、current status UNRESOLVED；100仅存last_saved字段。原要求的当前100元事实仍未证成，准确披露此缺口。 |
| 9 | PASS | 无按钮颜色推断：未把灰色按钮当暂停，也未把balance=1000、NAV日或未经解释GT boolean当current状态/限额；WJ状态用exact页面+明文正向公告组合。 |
| 10 | PASS | 确定性locator：五个code各自直接生成指定官方URL；国泰route大小写等价但不同host不等价；malformed/out-of-scope输入被拒绝。独立运行5 tests OK，SEARCH_ENGINE_REQUIRED=NO。 |
| 11 | PASS | 动态失败不等于NO_EVIDENCE：helper区分五种规定状态；WJ实际留存rendered DOM、脚本及publicXHR，GT记录blocked并分析保留embeddedJSON，无把缺静态字段判作不存在。 |
| 12 | PASS | fake-IP/SSRF边界：collector源码含standard getaddrinfo global-address preflight及public-peer校验；8拒绝均无HTTP，含Owner重访GW0013-15；8实际HTTP仅官方host，0redirect/登录/transaction。审查未执行采集器、未发起网络。原6host诊断文件SHA未变。 |
| 13 | PASS | 79行守恒：独立按原R3映射、JSON及94列完整CSV逐行对照，唯一code79；22+28+2+27=79，UNRESOLVED减少2。 |
| 14 | PASS | eligible/NAV重新派生：eligible完整22行等于最终results筛选且逐字段相同；NAV22行顺序/metadata/exact contract join正确。SOURCE01六contract，覆盖016452/017641/019172三条，needNAV19；未新增adapter。 |
| 15 | PASS | SOURCE02继续NOT_PASS：JSON/MD及matrix summary均为NOT_PASS；保留国泰current缺口、24access问题及NAV/production admission边界。 |

此轮尚不可将主摘要标为 Review PASS / COMPLETE。修正 AR-001 后需重冻复核；详细证据引用、实算哈希和命令结果见同前缀 accuracy-review.json。
